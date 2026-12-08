"""Database tables for Open Hours.

This is the only place the schema is defined. Two things here are part of
the design rather than plain storage:

* Slot and Appointment carry database constraints that refuse an overbooked
  slot even if application code forgets the lock (ADR-003).
* Event is append-only. A database trigger (see migration 0002) rejects any
  UPDATE or DELETE on it (ADR-004).
"""
import secrets

from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as DjangoUserManager
from django.db import models
from django.db.models import F, Q


class UserManager(DjangoUserManager):
    """Accounts made with `manage.py createsuperuser` are administrators, so a new install has someone who can manage it."""

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("role", "administrator")
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = "student", "Student"
        INSTRUCTOR = "instructor", "Instructor"
        ADVISOR = "advisor", "Advisor"
        ADMINISTRATOR = "administrator", "Administrator"

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STUDENT)
    calendar_token = models.CharField(max_length=64, unique=True, editable=False)

    objects = UserManager()

    def save(self, *args, **kwargs):
        if not self.calendar_token:
            self.calendar_token = secrets.token_urlsafe(32)
        super().save(*args, **kwargs)

    @property
    def display_name(self):
        return self.get_full_name() or self.username

    @property
    def teaches(self):
        return self.role in (self.Role.INSTRUCTOR, self.Role.ADVISOR)


class Course(models.Model):
    code = models.CharField(max_length=20)
    title = models.CharField(max_length=120)
    term = models.CharField(max_length=20)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["code", "term"], name="course_code_term_unique")]

    def __str__(self):
        return f"{self.code}: {self.title}"


class Section(models.Model):
    """One offering of a course, or an advisor's advisee list. Holds the booking policy."""

    class Kind(models.TextChoices):
        COURSE = "course", "Course section"
        ADVISING = "advising", "Advisee list"

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="sections")
    instructor = models.ForeignKey(User, on_delete=models.PROTECT, related_name="sections_taught")
    number = models.CharField(max_length=10)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.COURSE)
    weekly_booking_limit = models.PositiveIntegerField(default=2)
    booking_window_days = models.PositiveIntegerField(default=14)

    def __str__(self):
        return f"{self.course.code}-{self.number}"

    @property
    def label(self):
        if self.kind == self.Kind.ADVISING:
            return f"Advising with {self.instructor.display_name}"
        return f"{self.course.code}: {self.course.title}"


class Enrollment(models.Model):
    """A student's membership of a section. The only source of booking eligibility."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        DROPPED = "dropped", "Dropped"

    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="enrollments")
    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name="enrollments")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    effective_from = models.DateField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["student", "section"], name="enrollment_unique")]


class AvailabilityRule(models.Model):
    """A recurring weekly pattern an instructor publishes. Edited, never booked directly."""

    instructor = models.ForeignKey(User, on_delete=models.CASCADE, related_name="availability_rules")
    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name="availability_rules")
    day_of_week = models.PositiveSmallIntegerField()  # 0 = Monday
    start_time = models.TimeField()
    end_time = models.TimeField()
    slot_minutes = models.PositiveIntegerField(default=20)
    capacity = models.PositiveIntegerField(default=1)
    effective_from = models.DateField(auto_now_add=True)
    active = models.BooleanField(default=True)
    version = models.PositiveIntegerField(default=1)  # bumped on every change; guards stale previews

    DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

    @property
    def day_name(self):
        return self.DAYS[self.day_of_week]


class Slot(models.Model):
    """One bookable interval generated from a rule. Owns capacity; the only row a lock is taken on."""

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        CLOSED = "closed", "Closed"

    rule = models.ForeignKey(AvailabilityRule, null=True, blank=True, on_delete=models.SET_NULL, related_name="slots")
    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name="slots")
    instructor = models.ForeignKey(User, on_delete=models.CASCADE, related_name="slots")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    capacity = models.PositiveIntegerField(default=1)
    remaining = models.IntegerField(default=1)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)

    class Meta:
        ordering = ["starts_at"]
        constraints = [
            # ADR-003 backstop: capacity can never go negative, whatever the code does.
            models.CheckConstraint(condition=Q(remaining__gte=0) & Q(remaining__lte=F("capacity")), name="slot_remaining_within_capacity"),
            models.UniqueConstraint(fields=["instructor", "starts_at"], condition=Q(status="open"), name="slot_one_open_per_instructor_time"),
        ]
        indexes = [models.Index(fields=["section", "starts_at"])]


class Appointment(models.Model):
    """A booking. It keeps its own start and end time, so it survives the rule and slot that produced it (ADR-008)."""

    class State(models.TextChoices):
        CONFIRMED = "confirmed", "Confirmed"
        CANCELLED = "cancelled", "Cancelled"
        NO_SHOW = "no_show", "No-show"

    slot = models.ForeignKey(Slot, null=True, blank=True, on_delete=models.SET_NULL, related_name="appointments")
    section = models.ForeignKey(Section, on_delete=models.PROTECT, related_name="appointments")
    instructor = models.ForeignKey(User, on_delete=models.PROTECT, related_name="appointments_hosted")
    student = models.ForeignKey(User, on_delete=models.PROTECT, related_name="appointments")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    topic = models.TextField(blank=True)
    state = models.CharField(max_length=10, choices=State.choices, default=State.CONFIRMED)
    seat_no = models.PositiveIntegerField(default=1)
    outside_availability = models.BooleanField(default=False)  # kept after its rule changed; an explicit exception
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["starts_at"]
        constraints = [
            # ADR-003 backstop: one confirmed booking per seat of a slot, and one per student per slot.
            models.UniqueConstraint(fields=["slot", "seat_no"], condition=Q(state="confirmed"), name="appointment_one_per_seat"),
            models.UniqueConstraint(fields=["slot", "student"], condition=Q(state="confirmed"), name="appointment_one_per_student_slot"),
        ]


class WaitlistEntry(models.Model):
    class State(models.TextChoices):
        WAITING = "waiting", "Waiting"
        PROMOTED = "promoted", "Promoted"
        REMOVED = "removed", "Removed"

    slot = models.ForeignKey(Slot, on_delete=models.CASCADE, related_name="waitlist")
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="waitlist_entries")
    state = models.CharField(max_length=10, choices=State.choices, default=State.WAITING)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["joined_at", "id"]
        constraints = [
            models.UniqueConstraint(fields=["slot", "student"], condition=Q(state="waiting"), name="waitlist_one_place_per_student"),
        ]


class RescheduleProposal(models.Model):
    """An offered alternative time. It holds a seat on the proposed slot until it is answered or expires (ADR-007)."""

    class State(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"
        EXPIRED = "expired", "Expired"

    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE, related_name="proposals")
    proposed_slot = models.ForeignKey(Slot, on_delete=models.CASCADE, related_name="proposals")
    expires_at = models.DateTimeField()
    state = models.CharField(max_length=10, choices=State.choices, default=State.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["appointment"], condition=Q(state="pending"), name="proposal_one_pending_per_appointment"),
        ]


class SessionNote(models.Model):
    """Instructor notes on an appointment. Private notes never appear in a student-facing response (NFR-8)."""

    class Visibility(models.TextChoices):
        PRIVATE = "private", "Private to instructor"
        SHARED = "shared", "Shared with student"

    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE, related_name="notes")
    author = models.ForeignKey(User, on_delete=models.PROTECT)
    body = models.TextField()
    visibility = models.CharField(max_length=10, choices=Visibility.choices, default=Visibility.PRIVATE)
    created_at = models.DateTimeField(auto_now_add=True)


class Event(models.Model):
    """One immutable record of a state change. The history of record (ADR-004).

    References are plain ids, not foreign keys, so the history never changes
    when another row is edited or removed.
    """

    type = models.CharField(max_length=40)
    appointment_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    slot_id = models.BigIntegerField(null=True, blank=True)
    rule_id = models.BigIntegerField(null=True, blank=True)
    actor_id = models.BigIntegerField(null=True, blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True)
    payload = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-occurred_at", "-id"]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValueError("The event log is append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("The event log is append-only.")


class NotificationJob(models.Model):
    """A message waiting for the worker. Written inside the business transaction, delivered outside it (ADR-005)."""

    class State(models.TextChoices):
        QUEUED = "queued", "Queued"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=40)
    subject = models.CharField(max_length=200)
    body = models.TextField()
    state = models.CharField(max_length=10, choices=State.choices, default=State.QUEUED)
    attempts = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    next_attempt_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class UnprotectedSlot(models.Model):
    """Used only by the concurrency test's comparison run. It has no lock and no constraint, on purpose."""

    remaining = models.IntegerField(default=1)


class UnprotectedBooking(models.Model):
    slot = models.ForeignKey(UnprotectedSlot, on_delete=models.CASCADE, related_name="bookings")
    student_name = models.CharField(max_length=80)
