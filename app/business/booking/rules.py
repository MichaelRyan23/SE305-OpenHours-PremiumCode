"""Booking eligibility (DFD process 2.0).

These checks run before the slot lock is taken, so a request that was never
going to succeed does not hold a popular slot while it is refused.
"""
from datetime import timedelta

from app.persistence.repositories import identity, scheduling
from app.shared.errors import DomainError
from app.shared.time import now, week_bounds


def check_eligibility(student_id, slot, *, exclude_appointment_id=None):
    section = slot.section
    if not identity.is_enrolled(student_id, section.id):
        raise DomainError("E-3.3.2")

    current = now()
    if slot.status != slot.Status.OPEN or slot.starts_at <= current:
        raise DomainError("E-3.3.3", "This slot is no longer open for booking.")
    if slot.starts_at > current + timedelta(days=section.booking_window_days):
        raise DomainError("E-3.3.3", f"This section accepts bookings up to {section.booking_window_days} days ahead.")

    week_start, week_end = week_bounds(slot.starts_at)
    booked = scheduling.student_bookings_in_window(student_id, section.id, week_start, week_end, exclude_appointment_id)
    if booked >= section.weekly_booking_limit:
        raise DomainError("E-3.3.4", f"This section allows {section.weekly_booking_limit} appointments per week.")

    if scheduling.student_has_overlap(student_id, slot.starts_at, slot.ends_at, exclude_appointment_id):
        raise DomainError("E-3.3.5")
