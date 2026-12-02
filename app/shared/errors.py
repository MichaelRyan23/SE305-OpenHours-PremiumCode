"""Exception codes from the Requirements Document.

Every rejection the system gives a user carries one of these codes, so a
failure is always named and actionable instead of a generic error.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Code:
    code: str
    name: str
    message: str


CATALOG = {
    c.code: c
    for c in [
        Code("E-3.3.1", "SLOT_TAKEN", "That slot has no seats left. You can join the waitlist."),
        Code("E-3.3.2", "NOT_ENROLLED", "This slot is not available to you."),
        Code("E-3.3.3", "WINDOW_CLOSED", "This slot is outside the booking window for the section."),
        Code("E-3.3.4", "LIMIT_EXCEEDED", "You have reached the weekly booking limit for this section."),
        Code("E-3.3.5", "OVERLAP", "You already have an appointment that overlaps this time."),
        Code("E-3.3.6", "LOCK_TIMEOUT", "The system was busy and nothing was booked. Please try again."),
        Code("E-3.3.7", "PROMOTION_SKIPPED", "A waitlisted student was skipped because of a conflict and keeps their place."),
        Code("E-3.3.8", "NOTIFICATION_FAILED", "The booking is confirmed, but the notification could not be delivered yet."),
        Code("E-3.4.1", "UNRESOLVED_APPOINTMENTS", "Every affected appointment needs a resolution before the change can be applied."),
        Code("E-3.4.3", "PROPOSAL_EXPIRED", "This reschedule offer has expired. The original appointment was kept."),
        Code("E-3.4.5", "STALE_PREVIEW", "The availability or its bookings changed since this preview was made. Review the new preview."),
        Code("E-3.4.6", "LOG_WRITE_FAILED", "The change could not be recorded, so nothing was changed."),
    ]
}


class DomainError(Exception):
    """A named, expected refusal. Raising it inside a transaction rolls the transaction back."""

    def __init__(self, code, detail=None):
        entry = CATALOG[code]
        self.code = entry.code
        self.name = entry.name
        self.message = detail or entry.message
        super().__init__(f"{self.code} {self.name}: {self.message}")

    @property
    def offers_waitlist(self):
        return self.code == "E-3.3.1"
