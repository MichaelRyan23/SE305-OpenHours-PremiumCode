"""TC-3.3.1: N students request one slot at the same instant.

These tests use real PostgreSQL connections on real threads. A mocked
database cannot show whether a row lock works.
"""
import threading

from django.db import IntegrityError, connection, transaction
from django.test import TransactionTestCase

from app.business.booking import race_check
from app.business.booking import service as booking
from app.persistence.models import Appointment, Slot
from app.shared.errors import DomainError
from tests import support


class BookingRaceTests(TransactionTestCase):
    def setUp(self):
        self.instructor = support.user("host", "instructor")
        self.section = support.section(self.instructor)

    def race(self, students, slot):
        barrier, outcomes = threading.Barrier(len(students)), []

        def attempt(student):
            try:
                barrier.wait(timeout=10)
                booking.book(student.id, slot.id, "race")
                outcomes.append("CONFIRMED")
            except DomainError as refusal:
                outcomes.append(refusal.code)
            finally:
                connection.close()

        threads = [threading.Thread(target=attempt, args=(s,)) for s in students]
        [t.start() for t in threads]
        [t.join() for t in threads]
        return outcomes

    def students(self, count):
        people = [support.user(f"s{i}") for i in range(count)]
        for person in people:
            support.enroll(person, self.section)
        return people

    def test_one_seat_goes_to_exactly_one_of_twenty_students(self):
        slot = support.slot(self.section, capacity=1)
        outcomes = self.race(self.students(20), slot)
        self.assertEqual(outcomes.count("CONFIRMED"), 1)
        self.assertEqual(outcomes.count("E-3.3.1"), 19)
        self.assertEqual(Appointment.objects.filter(slot=slot, state="confirmed").count(), 1)
        self.assertEqual(Slot.objects.get(pk=slot.pk).remaining, 0)

    def test_three_seats_go_to_exactly_three_students(self):
        slot = support.slot(self.section, capacity=3)
        outcomes = self.race(self.students(20), slot)
        self.assertEqual(outcomes.count("CONFIRMED"), 3)
        self.assertEqual(Appointment.objects.filter(slot=slot, state="confirmed").count(), 3)
        self.assertEqual(sorted(Appointment.objects.filter(slot=slot).values_list("seat_no", flat=True)), [1, 2, 3])

    def test_repeated_races_never_overbook(self):
        students = self.students(12)
        for round_number in range(10):
            slot = support.slot(self.section, days_ahead=2, hour=8, minute=round_number * 5, minutes=5)
            Appointment.objects.all().delete()
            outcomes = self.race(students, slot)
            self.assertEqual(outcomes.count("CONFIRMED"), 1, f"round {round_number}")

    def test_database_refuses_a_second_booking_even_without_the_lock(self):
        """ADR-003 backstop: code that skips the service and the lock still cannot overbook."""
        slot = support.slot(self.section, capacity=1)
        first, second = self.students(2)
        fields = dict(slot=slot, section=self.section, instructor=self.instructor,
                      starts_at=slot.starts_at, ends_at=slot.ends_at, seat_no=1)
        Appointment.objects.create(student=first, **fields)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Appointment.objects.create(student=second, **fields)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Slot.objects.filter(pk=slot.pk).update(remaining=-1)

    def test_a_lock_that_never_arrives_returns_lock_timeout_and_writes_nothing(self):
        slot = support.slot(self.section, capacity=1)
        student = self.students(1)[0]
        holding, release = threading.Event(), threading.Event()

        def hold_the_lock():
            with transaction.atomic():
                Slot.objects.select_for_update().get(pk=slot.pk)
                holding.set()
                release.wait(timeout=10)
            connection.close()

        holder = threading.Thread(target=hold_the_lock)
        holder.start()
        holding.wait(timeout=5)
        try:
            with self.settings(LOCK_TIMEOUT_MS=200):
                with self.assertRaises(DomainError) as raised:
                    booking.book(student.id, slot.id, "blocked")
            self.assertEqual(raised.exception.code, "E-3.3.6")
        finally:
            release.set()
            holder.join()
        self.assertEqual(Appointment.objects.count(), 0)

    def test_race_test_tool_safe_and_naive(self):
        safe = race_check.run_safe(count=15, capacity=1)
        self.assertEqual((safe["winners"], safe["confirmed"], safe["remaining"]), (1, 1, 0))
        naive = race_check.run_naive(count=15, capacity=1)
        self.assertGreater(naive["confirmed"], 1)  # the unprotected version overbooks
