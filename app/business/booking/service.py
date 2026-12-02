"""Appointment booking and concurrency control (W3.3).

book() is the path the first engineering challenge is about. Two students
may request the same slot at the same instant; at most one may get each seat.

    1. Eligibility is checked with no lock held.
    2. One transaction: lock the slot row, read remaining, write the
       appointment, decrement, append the event, queue the notification, commit.
    3. Mail is sent later by the worker, outside this transaction.

The second request cannot read the slot row until the first commits, so both
can never see the same seat as free. The uniqueness constraints on the
appointment table are the backstop if any future code path skips the lock.
"""
from app.business import notification_contracts as notify
from app.business import waitlist
from app.business.booking import rules, seating
from app.persistence import transactions as tx
from app.persistence.repositories import events, scheduling
from app.shared.errors import DomainError


def book(student_id, slot_id, topic="", actor_id=None):
    slot = scheduling.get_slot(slot_id)
    rules.check_eligibility(student_id, slot)  # outside the transaction

    try:
        with tx.atomic():
            tx.bound_lock_wait()                      # a lock that never arrives must not hang the request
            locked = scheduling.lock_slot(slot_id)    # SELECT ... FOR UPDATE
            if locked.status != locked.Status.OPEN or locked.remaining <= 0:
                raise DomainError("E-3.3.1")
            appointment = seating.seat(locked, student_id, topic.strip())
            events.append("BOOKED", actor_id=actor_id or student_id, appointment_id=appointment.id,
                          slot_id=slot_id, student_id=student_id, seat_no=appointment.seat_no)
            notify.booking_confirmed(appointment, slot.section.label)  # queue row only; no mail is sent here
            return appointment
    except tx.IntegrityError as exc:
        # The database refused a second booking of the same seat. Nothing was written.
        raise DomainError("E-3.3.1") from exc
    except tx.OperationalError as exc:
        if tx.is_lock_timeout(exc):
            raise DomainError("E-3.3.6") from exc
        raise


def cancel(appointment_id, actor_id, reason=""):
    """Cancel, release the seat and promote from the waitlist, all in one transaction (ADR-006)."""
    with tx.atomic():
        tx.bound_lock_wait()
        appointment = scheduling.lock_appointment(appointment_id)
        return cancel_locked(appointment, actor_id, reason)


def cancel_locked(appointment, actor_id, reason=""):
    """Cancel an appointment the caller has already locked, inside the caller's transaction."""
    from app.business.synchronization import proposals  # imported here to avoid an import cycle

    if appointment.state != appointment.State.CONFIRMED:
        return appointment
    appointment.state = appointment.State.CANCELLED
    appointment.save(update_fields=["state"])
    events.append("CANCELLED", actor_id=actor_id, appointment_id=appointment.id, slot_id=appointment.slot_id, reason=reason)
    proposals.withdraw_for(appointment, actor_id)

    if appointment.slot_id:
        slot = scheduling.lock_slot(appointment.slot_id)
        if slot.status == slot.Status.OPEN:
            slot.remaining += 1
            slot.save(update_fields=["remaining"])
            waitlist.promote_next(slot, actor_id)  # same transaction: the freed seat is never publicly bookable
    notify.appointment_cancelled(appointment, reason)
    return appointment


# ---- reads for the presentation layer ---------------------------------------
get_appointment = scheduling.get_appointment
upcoming_for_student = scheduling.upcoming_for_student
history_for_student = scheduling.history_for_student
upcoming_for_instructor = scheduling.upcoming_for_instructor
all_for_instructor = scheduling.all_for_instructor
confirmed_for_user_feed = scheduling.confirmed_for_user_feed
