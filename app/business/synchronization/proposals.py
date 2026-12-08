"""Reschedule offers that hold a seat until answered or expired (ADR-007).

All three outcomes have defined behavior:
    accepted  the appointment moves to the offered slot
    declined  the held seat is released, the original appointment is kept as an exception
    expired   same as declined, with nobody having to act (E-3.4.3)
"""
from datetime import timedelta

from django.conf import settings

from app.business import notification_contracts as notify
from app.business import waitlist
from app.persistence import transactions as tx
from app.persistence.repositories import events, scheduling
from app.shared.errors import DomainError
from app.shared.time import now


def offer(locked_appointment, slot_id, actor_id):
    """Offer a new time and hold one seat on it. Runs inside the caller's transaction."""
    slot = scheduling.lock_slot(slot_id)
    if slot.status != slot.Status.OPEN or slot.remaining <= 0:
        raise DomainError("E-3.3.1", "The proposed time has no seats left. Pick another time.")
    slot.remaining -= 1  # the hold
    slot.save(update_fields=["remaining"])
    expires_at = now() + timedelta(hours=settings.PROPOSAL_TTL_HOURS)
    proposal = scheduling.create_proposal(locked_appointment, slot, expires_at)
    events.append("RESCHEDULE_OFFERED", actor_id=actor_id, appointment_id=locked_appointment.id, slot_id=slot.id,
                  proposed_start=slot.starts_at.isoformat(), expires_at=expires_at.isoformat())
    notify.reschedule_offered(locked_appointment, slot.starts_at, expires_at)
    return proposal


def accept(proposal_id, student_id):
    expired = False
    with tx.atomic():
        tx.bound_lock_wait()
        proposal = scheduling.lock_proposal(proposal_id)
        appointment = scheduling.lock_appointment(proposal.appointment_id)
        if appointment.student_id != student_id:
            raise PermissionError("This offer belongs to another student.")
        if proposal.state != proposal.State.PENDING:
            raise DomainError("E-3.4.3", "This offer is no longer open.")
        if proposal.expires_at <= now():
            _release(proposal, appointment, proposal.State.EXPIRED, actor_id=None)
            expired = True
        else:
            new_slot = scheduling.lock_slot(proposal.proposed_slot_id)
            if scheduling.student_has_overlap(student_id, new_slot.starts_at, new_slot.ends_at, exclude_id=appointment.id):
                raise DomainError("E-3.3.5")
            old_slot_id, old_start = appointment.slot_id, appointment.starts_at
            appointment.slot = new_slot                      # the held seat becomes this appointment's seat
            appointment.starts_at, appointment.ends_at = new_slot.starts_at, new_slot.ends_at
            appointment.seat_no = scheduling.lowest_free_seat(new_slot.id, new_slot.capacity)
            appointment.outside_availability = False
            appointment.save(update_fields=["slot", "starts_at", "ends_at", "seat_no", "outside_availability"])
            proposal.state = proposal.State.ACCEPTED
            proposal.save(update_fields=["state"])
            events.append("RESCHEDULED", actor_id=student_id, appointment_id=appointment.id, slot_id=new_slot.id,
                          previous_start=old_start.isoformat(), new_start=new_slot.starts_at.isoformat())
            if old_slot_id and old_slot_id != new_slot.id:
                old_slot = scheduling.lock_slot(old_slot_id)
                if old_slot.status == old_slot.Status.OPEN:
                    old_slot.remaining += 1
                    old_slot.save(update_fields=["remaining"])
                    waitlist.promote_next(old_slot, student_id)
            notify.reschedule_answered(appointment, "accepted")
    if expired:
        raise DomainError("E-3.4.3")


def decline(proposal_id, student_id):
    with tx.atomic():
        tx.bound_lock_wait()
        proposal = scheduling.lock_proposal(proposal_id)
        appointment = scheduling.lock_appointment(proposal.appointment_id)
        if appointment.student_id != student_id:
            raise PermissionError("This offer belongs to another student.")
        if proposal.state == proposal.State.PENDING:
            _release(proposal, appointment, proposal.State.DECLINED, actor_id=student_id)


def expire_due(force=False):
    """Expire every pending offer past its deadline. With force=True (evaluation tools only), expire all pending offers now."""
    count = 0
    for proposal_id in scheduling.pending_proposal_ids(None if force else now()):
        with tx.atomic():
            proposal = scheduling.lock_proposal(proposal_id)
            if proposal.state != proposal.State.PENDING:
                continue
            appointment = scheduling.lock_appointment(proposal.appointment_id)
            _release(proposal, appointment, proposal.State.EXPIRED, actor_id=None)
            count += 1
    return count


def withdraw_for(locked_appointment, actor_id):
    """The appointment itself is being cancelled, so any open offer on it ends and its hold is released."""
    for proposal in locked_appointment.proposals.filter(state="pending"):
        proposal = scheduling.lock_proposal(proposal.id)
        _release(proposal, locked_appointment, proposal.State.DECLINED, actor_id, keep_original=False)


def _release(proposal, appointment, final_state, actor_id, keep_original=True):
    slot = scheduling.lock_slot(proposal.proposed_slot_id)
    if slot.status == slot.Status.OPEN:
        slot.remaining += 1  # the held seat goes back to general availability
        slot.save(update_fields=["remaining"])
        waitlist.promote_next(slot, actor_id)
    proposal.state = final_state
    proposal.save(update_fields=["state"])
    if keep_original:
        appointment.outside_availability = True  # stays where it was, flagged as an exception
        appointment.save(update_fields=["outside_availability"])
        notify.reschedule_answered(appointment, final_state)
    code = {"code": "E-3.4.3"} if final_state == proposal.State.EXPIRED else {}
    events.append("RESCHEDULE_" + final_state.upper(), actor_id=actor_id, appointment_id=appointment.id, slot_id=slot.id, **code)


pending_for_student = scheduling.pending_proposals_for_student
pending_for_instructor = scheduling.pending_proposals_for_instructor
