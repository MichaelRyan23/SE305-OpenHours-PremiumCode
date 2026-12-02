"""What each notification says. Messages are queued here and sent later by the worker (ADR-005)."""
from app.persistence import notification_queue
from django.utils import dateformat

from app.shared.time import local


def _when(dt):
    return dateformat.format(local(dt), "D M j, g:i A")


def _queue(recipient_id, kind, subject, lines):
    notification_queue.enqueue(recipient_id, kind, subject, "\n".join(lines))


def booking_confirmed(appt, section_label):
    _queue(appt.student_id, "booking_confirmed", f"Appointment confirmed: {_when(appt.starts_at)}",
           [f"Your appointment for {section_label} is confirmed.", f"When: {_when(appt.starts_at)}"])
    _queue(appt.instructor_id, "booking_received", f"New appointment: {_when(appt.starts_at)}",
           [f"A student booked {_when(appt.starts_at)} for {section_label}."])


def promoted_from_waitlist(appt, section_label):
    _queue(appt.student_id, "waitlist_promoted", f"A seat opened: you are booked for {_when(appt.starts_at)}",
           [f"A seat opened for {section_label} and you were next on the waitlist.", f"When: {_when(appt.starts_at)}"])


def appointment_cancelled(appt, reason):
    for recipient in (appt.student_id, appt.instructor_id):
        _queue(recipient, "appointment_cancelled", f"Appointment cancelled: {_when(appt.starts_at)}",
               [f"The appointment on {_when(appt.starts_at)} was cancelled.", f"Reason: {reason or 'not given'}"])


def kept_as_exception(appt):
    _queue(appt.student_id, "appointment_kept", f"Your appointment is unchanged: {_when(appt.starts_at)}",
           ["Your instructor changed their availability.", f"Your appointment on {_when(appt.starts_at)} is kept as it is."])


def reschedule_offered(appt, proposed_start, expires_at):
    _queue(appt.student_id, "reschedule_offered", f"New time offered: {_when(proposed_start)}",
           ["Your instructor changed their availability.",
            f"Current time: {_when(appt.starts_at)}", f"Offered time: {_when(proposed_start)}",
            f"Please accept or decline by {_when(expires_at)}. If you do nothing, your current appointment is kept."])


def reschedule_answered(appt, outcome):
    _queue(appt.instructor_id, "reschedule_" + outcome, f"Reschedule offer {outcome}",
           [f"The offer for the appointment now at {_when(appt.starts_at)} was {outcome}."])


# ---- reads for the presentation layer ---------------------------------------
inbox_for = notification_queue.recent_for
outbox = notification_queue.recent
