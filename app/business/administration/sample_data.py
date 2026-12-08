"""Synthetic sample data. Every person, course and appointment here is invented."""
from datetime import time, timedelta

from django.contrib.auth.hashers import make_password

from app.business import availability
from app.business.booking import service as booking
from app.persistence import transactions as tx
from app.persistence.models import Course, Enrollment, Section, User
from app.persistence.repositories import maintenance
from app.persistence.repositories import events, scheduling
from app.shared.time import combine_local, local, now

SAMPLE_PASSWORD = "openhours-sample"
TERM = "Fall 2026"

PEOPLE = [
    # username, first, last, role
    ("riley", "Riley", "Vance", "administrator"),
    ("mhale", "Morgan", "Hale", "instructor"),
    ("tquinn", "Taylor", "Quinn", "instructor"),
    ("jpike", "Jordan", "Pike", "advisor"),
    ("avery", "Avery", "Stone", "student"),
    ("blake", "Blake", "Rivers", "student"),
    ("casey", "Casey", "Lin", "student"),
    ("devon", "Devon", "Park", "student"),
    ("emery", "Emery", "Shaw", "student"),
    ("finley", "Finley", "Cruz", "student"),
]


def reset():
    """Erase everything and load the sample data again."""
    maintenance.truncate_everything()
    return seed()


def seed():
    if User.objects.filter(username="mhale").exists():
        return False
    with tx.atomic():
        password = make_password(SAMPLE_PASSWORD)  # Argon2id
        users = {}
        for username, first, last, role in PEOPLE:
            users[username] = User.objects.create(
                username=username, first_name=first, last_name=last, role=role, password=password,
                email=f"{username}@openhours.example", is_staff=role == "administrator", is_superuser=role == "administrator")

        se305 = Course.objects.create(code="SE 305", title="Software Engineering", term=TERM)
        csc150 = Course.objects.create(code="CSC 150", title="Computer Science I", term=TERM)
        csc300 = Course.objects.create(code="CSC 300", title="Data Structures", term=TERM)
        advising = Course.objects.create(code="ADV", title="Academic Advising", term=TERM)

        s305 = Section.objects.create(course=se305, instructor=users["mhale"], number="01")
        s150 = Section.objects.create(course=csc150, instructor=users["mhale"], number="01")
        s300 = Section.objects.create(course=csc300, instructor=users["tquinn"], number="01")
        adv = Section.objects.create(course=advising, instructor=users["jpike"], number="A", kind=Section.Kind.ADVISING,
                                     weekly_booking_limit=1)

        students = [u for u in users.values() if u.role == "student"]
        for student in students:
            Enrollment.objects.create(student=student, section=s305)
        for name in ("avery", "blake", "casey"):
            Enrollment.objects.create(student=users[name], section=s150)
        for name in ("casey", "devon", "emery"):
            Enrollment.objects.create(student=users[name], section=s300)
        for name in ("avery", "devon", "finley"):
            Enrollment.objects.create(student=users[name], section=adv)

        m, q, p = users["mhale"].id, users["tquinn"].id, users["jpike"].id
        tuesday = availability.create_rule(m, s305.id, 1, time(13, 0), time(15, 0), 20, 1)
        availability.create_rule(m, s305.id, 3, time(10, 0), time(11, 0), 20, 2)
        availability.create_rule(m, s150.id, 2, time(14, 0), time(15, 0), 20, 1)
        availability.create_rule(q, s300.id, 0, time(11, 0), time(12, 0), 30, 1)
        availability.create_rule(p, adv.id, 4, time(9, 0), time(10, 30), 30, 1)

    # Three existing bookings under the Tuesday rule, so an availability change has something to affect.
    day = _next_weekday(1)
    for name, clock, topic in (("devon", time(13, 0), "Question about the design document rubric"),
                               ("emery", time(13, 40), "Help with the sequence diagram"),
                               ("finley", time(14, 20), "Review of project scope")):
        slot = scheduling.open_slot_at(m, combine_local(day, clock))
        booking.book(users[name].id, slot.id, topic)

    # One appointment in the past, so there is something to mark as a no-show.
    with tx.atomic():
        start = (now() - timedelta(days=1)).replace(minute=0, second=0, microsecond=0)
        past = scheduling.create_appointment(section=s305, instructor=users["mhale"], student=users["casey"],
                                             starts_at=start, ends_at=start + timedelta(minutes=20),
                                             topic="Midterm presentation feedback")
        events.append("BOOKED", actor_id=users["casey"].id, appointment_id=past.id, student_id=users["casey"].id, seeded=True)
    return True


def _next_weekday(weekday):
    """The next date with this weekday, strictly after today."""
    today = local(now()).date()
    return today + timedelta(days=(weekday - today.weekday() - 1) % 7 + 1)


def race_fixture(count):
    """A hidden section and `count` hidden students, used only by the concurrency test."""
    host, _ = User.objects.get_or_create(username="race_host", defaults={
        "first_name": "Race", "last_name": "Host", "role": "instructor", "password": "!"})
    course, _ = Course.objects.get_or_create(code="TEST 101", term=TERM, defaults={"title": "Concurrency Test"})
    section, _ = Section.objects.get_or_create(course=course, instructor=host, number="R",
                                               defaults={"weekly_booking_limit": 1000, "booking_window_days": 30})
    students = []
    for index in range(1, count + 1):
        student, created = User.objects.get_or_create(username=f"race{index:02d}", defaults={
            "first_name": "Race", "last_name": f"Student {index:02d}", "role": "student", "password": "!"})
        if created:
            Enrollment.objects.create(student=student, section=section)
        students.append(student)
    return section, students
