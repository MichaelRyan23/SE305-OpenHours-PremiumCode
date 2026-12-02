from django.test import TestCase

from app.business.booking import service as booking
from app.persistence.models import Event, NotificationJob, Slot
from app.shared.errors import DomainError
from tests import support


class EligibilityTests(TestCase):
    def setUp(self):
        self.instructor = support.user("host", "instructor")
        self.section = support.section(self.instructor, weekly_limit=2, window_days=14)
        self.student = support.user("stu")
        support.enroll(self.student, self.section)

    def refusal(self, student, slot):
        with self.assertRaises(DomainError) as raised:
            booking.book(student.id, slot.id)
        return raised.exception.code

    def test_booking_writes_appointment_event_and_queued_notification_together(self):
        slot = support.slot(self.section)
        appointment = booking.book(self.student.id, slot.id, "  Homework 3  ")
        self.assertEqual((appointment.state, appointment.topic, appointment.seat_no), ("confirmed", "Homework 3", 1))
        self.assertEqual((appointment.starts_at, appointment.ends_at), (slot.starts_at, slot.ends_at))
        self.assertEqual(Slot.objects.get(pk=slot.pk).remaining, 0)
        self.assertEqual(Event.objects.filter(type="BOOKED", appointment_id=appointment.id).count(), 1)
        self.assertEqual(NotificationJob.objects.filter(state="queued").count(), 2)  # student and instructor

    def test_not_enrolled(self):
        self.assertEqual(self.refusal(support.user("outsider"), support.slot(self.section)), "E-3.3.2")

    def test_window_closed_for_past_and_far_future_slots(self):
        self.assertEqual(self.refusal(self.student, support.slot(self.section, days_ahead=-1)), "E-3.3.3")
        self.assertEqual(self.refusal(self.student, support.slot(self.section, days_ahead=30)), "E-3.3.3")

    def test_weekly_limit(self):
        # Three slots in one Monday-to-Sunday week, at least two days out.
        base = support.next_weekday_offset(0) + 7
        booking.book(self.student.id, support.slot(self.section, days_ahead=base, hour=9).id)
        booking.book(self.student.id, support.slot(self.section, days_ahead=base + 1, hour=9).id)
        self.section.booking_window_days = 30
        self.section.save()
        self.assertEqual(self.refusal(self.student, support.slot(self.section, days_ahead=base + 2, hour=9)), "E-3.3.4")

    def test_overlap_with_another_appointment(self):
        other = support.section(self.instructor, code="CSC 150")
        support.enroll(self.student, other)
        booking.book(self.student.id, support.slot(self.section, hour=13, minute=0).id)
        second_host = support.user("host2", "instructor")
        other.instructor = second_host
        other.save()
        self.assertEqual(self.refusal(self.student, support.slot(other, hour=13, minute=10)), "E-3.3.5")

    def test_full_slot_is_slot_taken_and_offers_the_waitlist(self):
        slot = support.slot(self.section)
        booking.book(self.student.id, slot.id)
        late = support.user("late")
        support.enroll(late, self.section)
        with self.assertRaises(DomainError) as raised:
            booking.book(late.id, slot.id)
        self.assertEqual(raised.exception.code, "E-3.3.1")
        self.assertTrue(raised.exception.offers_waitlist)
