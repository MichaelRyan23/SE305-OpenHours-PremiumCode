"""Ordered waitlists and promotion (ADR-006)."""
from app.business import notification_contracts as notify
from app.business.booking import rules, seating
from app.persistence import transactions as tx
from app.persistence.repositories import events, identity, scheduling
from app.shared.errors import DomainError


class SeatAvailable(Exception):
    """The slot has a free seat, so there is nothing to wait for."""


def join(student_id, slot_id):
    slot = scheduling.get_slot(slot_id)
    if not identity.is_enrolled(student_id, slot.section_id):
        raise DomainError("E-3.3.2")
    with tx.atomic():
        tx.bound_lock_wait()
        locked = scheduling.lock_slot(slot_id)
        if locked.remaining > 0:
            raise SeatAvailable()
        existing = scheduling.waiting_entry(slot_id, student_id)
        if existing:
            return existing
        if scheduling.confirmed_on_slot(slot_id).filter(student_id=student_id).exists():
            raise DomainError("E-3.3.5", "You already hold a seat in this slot.")
        entry = scheduling.create_waitlist_entry(locked, student_id)
        events.append("WAITLIST_JOINED", actor_id=student_id, slot_id=slot_id, student_id=student_id)
        return entry


def leave(entry_id, student_id):
    with tx.atomic():
        entry = scheduling.get_waitlist_entry(entry_id)
        if entry.student_id != student_id or entry.state != entry.State.WAITING:
            return
        entry.state = entry.State.REMOVED
        entry.save(update_fields=["state"])
        events.append("WAITLIST_LEFT", actor_id=student_id, slot_id=entry.slot_id, student_id=student_id)


def promote_next(locked_slot, actor_id=None):
    """Give freed capacity to the waitlist.

    Runs inside the transaction that released the capacity, with the slot row
    still locked, so the freed seat is never visible to anyone browsing.
    A student who now has a conflict is skipped and keeps their place (E-3.3.7).
    """
    promoted = []
    section_label = None
    for entry in scheduling.waiting_entries(locked_slot.id):
        if locked_slot.remaining <= 0:
            break
        try:
            rules.check_eligibility(entry.student_id, locked_slot)
        except DomainError as refusal:
            events.append("PROMOTION_SKIPPED", actor_id=actor_id, slot_id=locked_slot.id,
                          student_id=entry.student_id, code="E-3.3.7", reason=refusal.code)
            continue
        appointment = seating.seat(locked_slot, entry.student_id)
        entry.state = entry.State.PROMOTED
        entry.save(update_fields=["state"])
        events.append("PROMOTED_FROM_WAITLIST", actor_id=actor_id, appointment_id=appointment.id,
                      slot_id=locked_slot.id, student_id=entry.student_id)
        section_label = section_label or scheduling.get_slot(locked_slot.id).section.label
        notify.promoted_from_waitlist(appointment, section_label)
        promoted.append(appointment)
    return promoted


def close_for_slot(slot_id, actor_id=None):
    """The slot is going away: everyone waiting on it is released."""
    for entry in scheduling.waiting_entries(slot_id):
        entry.state = entry.State.REMOVED
        entry.save(update_fields=["state"])
        events.append("WAITLIST_CLOSED", actor_id=actor_id, slot_id=slot_id, student_id=entry.student_id)


def for_student(student_id, after):
    entries = list(scheduling.waitlist_for_student(student_id, after))
    for entry in entries:
        entry.position = scheduling.waitlist_position(entry)
    return entries
