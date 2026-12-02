from app.persistence.models import Event


def append(type, *, actor_id=None, appointment_id=None, slot_id=None, rule_id=None, **payload):
    """Append one event. Call it inside the transaction that makes the change it records.

    If this write fails, the surrounding transaction fails with it, so no
    state change can exist without its record.
    """
    return Event.objects.create(
        type=type,
        actor_id=actor_id,
        appointment_id=appointment_id,
        slot_id=slot_id,
        rule_id=rule_id,
        payload=payload,
    )


def for_appointment(appointment_id):
    return Event.objects.filter(appointment_id=appointment_id).order_by("occurred_at", "id")


def recent(limit=200):
    return Event.objects.all()[:limit]


def recent_for_instructor(instructor_id, limit=200):
    from app.persistence.models import Appointment, AvailabilityRule

    appt_ids = Appointment.objects.filter(instructor_id=instructor_id).values("id")
    rule_ids = AvailabilityRule.objects.filter(instructor_id=instructor_id).values("id")
    from django.db.models import Q

    return Event.objects.filter(Q(appointment_id__in=appt_ids) | Q(rule_id__in=rule_ids))[:limit]
