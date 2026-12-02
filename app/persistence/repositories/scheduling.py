"""Queries and row locks for rules, slots, appointments, waitlists and proposals."""
from django.db.models import Count, Q

from app.persistence.models import Appointment, AvailabilityRule, RescheduleProposal, SessionNote, Slot, WaitlistEntry

CONFIRMED = Appointment.State.CONFIRMED


# ---- rules -----------------------------------------------------------------
def get_rule(rule_id):
    return AvailabilityRule.objects.select_related("section__course", "instructor").get(pk=rule_id)


def lock_rule(rule_id):
    return AvailabilityRule.objects.select_for_update().get(pk=rule_id)


def rules_for_instructor(instructor_id):
    return (
        AvailabilityRule.objects.filter(instructor_id=instructor_id, active=True)
        .select_related("section__course")
        .order_by("day_of_week", "start_time")
    )


def create_rule(**fields):
    return AvailabilityRule.objects.create(**fields)


# ---- slots -----------------------------------------------------------------
def get_slot(slot_id):
    return Slot.objects.select_related("section__course", "instructor").get(pk=slot_id)


def lock_slot(slot_id):
    """SELECT ... FOR UPDATE on one slot row. Blocks until the lock is granted or the lock timeout fires."""
    return Slot.objects.select_for_update().get(pk=slot_id)


def open_slot_at(instructor_id, starts_at):
    return Slot.objects.filter(instructor_id=instructor_id, starts_at=starts_at, status=Slot.Status.OPEN).first()


def create_slot(**fields):
    return Slot.objects.create(**fields)


def future_slots_of_rule(rule_id, after):
    return Slot.objects.filter(rule_id=rule_id, starts_at__gt=after, status=Slot.Status.OPEN)


def open_slots(section_id, start, end):
    return (
        Slot.objects.filter(section_id=section_id, status=Slot.Status.OPEN, starts_at__gte=start, starts_at__lt=end)
        .annotate(waiting=Count("waitlist", filter=Q(waitlist__state=WaitlistEntry.State.WAITING)))
        .order_by("starts_at")
    )


def open_slots_for_instructor(instructor_id, section_id, start, end):
    return Slot.objects.filter(
        instructor_id=instructor_id, section_id=section_id, status=Slot.Status.OPEN, starts_at__gte=start, starts_at__lt=end
    ).order_by("starts_at")


def slot_dates(section_id, start, end):
    return Slot.objects.filter(section_id=section_id, status=Slot.Status.OPEN, starts_at__gte=start, starts_at__lt=end).datetimes(
        "starts_at", "day"
    )


def slot_has_activity(slot_id):
    return (
        Appointment.objects.filter(slot_id=slot_id, state=CONFIRMED).exists()
        or RescheduleProposal.objects.filter(proposed_slot_id=slot_id, state=RescheduleProposal.State.PENDING).exists()
    )


# ---- appointments ----------------------------------------------------------
def get_appointment(appointment_id):
    return Appointment.objects.select_related("section__course", "instructor", "student", "slot").get(pk=appointment_id)


def lock_appointment(appointment_id):
    return Appointment.objects.select_for_update().get(pk=appointment_id)


def create_appointment(**fields):
    return Appointment.objects.create(**fields)


def confirmed_on_slot(slot_id):
    return Appointment.objects.filter(slot_id=slot_id, state=CONFIRMED)


def lowest_free_seat(slot_id, capacity):
    taken = set(confirmed_on_slot(slot_id).values_list("seat_no", flat=True))
    for seat in range(1, capacity + 1):
        if seat not in taken:
            return seat
    return capacity + 1  # no free seat; the unique constraint will refuse it


def student_has_overlap(student_id, starts_at, ends_at, exclude_id=None):
    qs = Appointment.objects.filter(student_id=student_id, state=CONFIRMED, starts_at__lt=ends_at, ends_at__gt=starts_at)
    if exclude_id:
        qs = qs.exclude(pk=exclude_id)
    return qs.exists()


def student_bookings_in_window(student_id, section_id, start, end, exclude_id=None):
    qs = Appointment.objects.filter(student_id=student_id, section_id=section_id, state=CONFIRMED, starts_at__gte=start, starts_at__lt=end)
    if exclude_id:
        qs = qs.exclude(pk=exclude_id)
    return qs.count()


def upcoming_for_student(student_id, after):
    return (
        Appointment.objects.filter(student_id=student_id, state=CONFIRMED, ends_at__gte=after)
        .select_related("section__course", "instructor")
        .order_by("starts_at")
    )


def history_for_student(student_id, before):
    return (
        Appointment.objects.filter(student_id=student_id)
        .exclude(state=CONFIRMED, ends_at__gte=before)
        .select_related("section__course", "instructor")
        .order_by("-starts_at")[:20]
    )


def upcoming_for_instructor(instructor_id, after):
    return (
        Appointment.objects.filter(instructor_id=instructor_id, state=CONFIRMED, ends_at__gte=after)
        .select_related("section__course", "student")
        .prefetch_related("notes")
        .order_by("starts_at")
    )


def all_for_instructor(instructor_id, limit=100):
    return (
        Appointment.objects.filter(instructor_id=instructor_id)
        .select_related("section__course", "student")
        .prefetch_related("notes")
        .order_by("-starts_at")[:limit]
    )


def confirmed_for_rule(rule_id, after):
    return (
        Appointment.objects.filter(slot__rule_id=rule_id, state=CONFIRMED, starts_at__gt=after)
        .select_related("student", "slot")
        .order_by("starts_at")
    )


def confirmed_for_user_feed(user):
    if user.teaches:
        qs = Appointment.objects.filter(instructor=user)
    else:
        qs = Appointment.objects.filter(student=user)
    return qs.filter(state=CONFIRMED).select_related("section__course", "instructor", "student").order_by("starts_at")


def add_note(appointment, author, body, visibility):
    return SessionNote.objects.create(appointment=appointment, author=author, body=body, visibility=visibility)


def shared_notes_for(appointment_ids):
    return SessionNote.objects.filter(appointment_id__in=appointment_ids, visibility=SessionNote.Visibility.SHARED)


# ---- waitlist --------------------------------------------------------------
def waiting_entries(slot_id):
    return WaitlistEntry.objects.filter(slot_id=slot_id, state=WaitlistEntry.State.WAITING).select_related("student").order_by("joined_at", "id")


def waiting_entry(slot_id, student_id):
    return WaitlistEntry.objects.filter(slot_id=slot_id, student_id=student_id, state=WaitlistEntry.State.WAITING).first()


def create_waitlist_entry(slot, student_id):
    return WaitlistEntry.objects.create(slot=slot, student_id=student_id)


def waitlist_for_student(student_id, after):
    return (
        WaitlistEntry.objects.filter(student_id=student_id, state=WaitlistEntry.State.WAITING, slot__starts_at__gte=after)
        .select_related("slot__section__course", "slot__instructor")
        .order_by("slot__starts_at")
    )


def waitlist_position(entry):
    return (
        WaitlistEntry.objects.filter(slot_id=entry.slot_id, state=WaitlistEntry.State.WAITING)
        .filter(Q(joined_at__lt=entry.joined_at) | Q(joined_at=entry.joined_at, id__lte=entry.id))
        .count()
    )


def get_waitlist_entry(entry_id):
    return WaitlistEntry.objects.select_related("slot").get(pk=entry_id)


# ---- reschedule proposals --------------------------------------------------
def create_proposal(appointment, proposed_slot, expires_at):
    return RescheduleProposal.objects.create(appointment=appointment, proposed_slot=proposed_slot, expires_at=expires_at)


def lock_proposal(proposal_id):
    return RescheduleProposal.objects.select_for_update().get(pk=proposal_id)


def pending_proposals_for_student(student_id):
    return (
        RescheduleProposal.objects.filter(appointment__student_id=student_id, state=RescheduleProposal.State.PENDING)
        .select_related("appointment__section__course", "appointment__instructor", "proposed_slot")
        .order_by("expires_at")
    )


def pending_proposals_for_instructor(instructor_id):
    return (
        RescheduleProposal.objects.filter(appointment__instructor_id=instructor_id, state=RescheduleProposal.State.PENDING)
        .select_related("appointment__student", "proposed_slot")
        .order_by("expires_at")
    )


def pending_proposal_ids(due_before=None):
    qs = RescheduleProposal.objects.filter(state=RescheduleProposal.State.PENDING)
    if due_before is not None:
        qs = qs.filter(expires_at__lte=due_before)
    return list(qs.values_list("id", flat=True))


def has_pending_proposal(appointment_id):
    return RescheduleProposal.objects.filter(appointment_id=appointment_id, state=RescheduleProposal.State.PENDING).exists()
