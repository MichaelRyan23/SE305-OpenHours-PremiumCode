from app.persistence.repositories import scheduling


def seat(locked_slot, student_id, topic=""):
    """Write the appointment and take one unit of capacity.

    The caller must hold the row lock on the slot and must already have
    checked that remaining > 0.
    """
    appointment = scheduling.create_appointment(
        slot=locked_slot,
        section_id=locked_slot.section_id,
        instructor_id=locked_slot.instructor_id,
        student_id=student_id,
        starts_at=locked_slot.starts_at,  # the appointment keeps its own time (ADR-008)
        ends_at=locked_slot.ends_at,
        topic=topic,
        seat_no=scheduling.lowest_free_seat(locked_slot.id, locked_slot.capacity),
    )
    locked_slot.remaining -= 1
    locked_slot.save(update_fields=["remaining"])
    return appointment
