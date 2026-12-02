"""Small builders shared by the tests."""
from datetime import time, timedelta

from app.business import availability
from app.persistence.models import Course, Enrollment, Section, User
from app.persistence.repositories import scheduling
from app.shared.time import combine_local, local, now


def user(username, role="student"):
    return User.objects.create(username=username, first_name=username.title(), role=role, email=f"{username}@test.example")


def section(instructor, code="SE 305", weekly_limit=2, window_days=14):
    course = Course.objects.create(code=code, title="Test course", term="T")
    return Section.objects.create(course=course, instructor=instructor, number="01",
                                  weekly_booking_limit=weekly_limit, booking_window_days=window_days)


def enroll(student, sec):
    return Enrollment.objects.create(student=student, section=sec)


def slot(sec, days_ahead=2, hour=13, minute=0, capacity=1, minutes=20):
    starts_at = combine_local(local(now()).date() + timedelta(days=days_ahead), time(hour, minute))
    return scheduling.create_slot(section_id=sec.id, instructor_id=sec.instructor_id, starts_at=starts_at,
                                  ends_at=starts_at + timedelta(minutes=minutes), capacity=capacity, remaining=capacity)


def next_weekday_offset(weekday):
    today = local(now()).date()
    return (weekday - today.weekday() - 1) % 7 + 1


def rule(sec, weekday, start=time(13, 0), end=time(15, 0), minutes=20, capacity=1):
    return availability.create_rule(sec.instructor_id, sec.id, weekday, start, end, minutes, capacity)
