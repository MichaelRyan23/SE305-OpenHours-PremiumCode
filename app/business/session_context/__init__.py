"""Session context: notes, no-show marks and history (W3.5)."""
from app.persistence import transactions as tx
from app.persistence.repositories import events, scheduling
from app.shared.time import now


def add_note(appointment_id, author_id, body, shared=False):
    appointment = scheduling.get_appointment(appointment_id)
    if appointment.instructor_id != author_id:
        raise PermissionError("Only the instructor of this appointment can add notes.")
    visibility = "shared" if shared else "private"
    with tx.atomic():
        note = scheduling.add_note(appointment, appointment.instructor, body.strip(), visibility)
        events.append("NOTE_ADDED", actor_id=author_id, appointment_id=appointment.id, visibility=visibility)
        return note


def mark_no_show(appointment_id, actor_id):
    """Record that the student did not attend. The system records it and applies no penalty."""
    with tx.atomic():
        appointment = scheduling.lock_appointment(appointment_id)
        if appointment.instructor_id != actor_id:
            raise PermissionError("Only the instructor of this appointment can mark a no-show.")
        if appointment.state != appointment.State.CONFIRMED or appointment.starts_at > now():
            return appointment
        appointment.state = appointment.State.NO_SHOW
        appointment.save(update_fields=["state"])
        events.append("NO_SHOW", actor_id=actor_id, appointment_id=appointment.id)
        return appointment


def shared_notes(appointment_ids):
    """Notes a student may see. Private notes are filtered out here, never in a template (NFR-8)."""
    notes = {}
    for note in scheduling.shared_notes_for(appointment_ids):
        notes.setdefault(note.appointment_id, []).append(note)
    return notes


history_of = events.for_appointment
recent_events = events.recent
recent_events_for_instructor = events.recent_for_instructor
