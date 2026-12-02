from unittest import mock

from django.core import mail
from django.db import DatabaseError, transaction
from django.test import TestCase, override_settings

from app.business import session_context, waitlist
from app.business.booking import service as booking
from app.persistence.models import Appointment, Event, NotificationJob, Slot, WaitlistEntry
from app.persistence.repositories import events
from app.shared.errors import DomainError
from app.worker import notifications
from tests import support


class WaitlistTests(TestCase):
    def setUp(self):
        self.instructor = support.user("host", "instructor")
        self.section = support.section(self.instructor)
        self.a, self.b, self.c = (support.user(n) for n in "abc")
        for student in (self.a, self.b, self.c):
            support.enroll(student, self.section)
        self.slot = support.slot(self.section)
        self.first = booking.book(self.a.id, self.slot.id)

    def test_cannot_wait_for_a_slot_with_a_free_seat(self):
        with self.assertRaises(waitlist.SeatAvailable):
            waitlist.join(self.b.id, support.slot(self.section, hour=15).id)

    def test_cancellation_promotes_the_first_waiting_student_in_the_same_transaction(self):
        waitlist.join(self.b.id, self.slot.id)
        waitlist.join(self.c.id, self.slot.id)
        booking.cancel(self.first.id, self.a.id, "cannot attend")
        promoted = Appointment.objects.get(slot=self.slot, state="confirmed")
        self.assertEqual(promoted.student_id, self.b.id)
        self.assertEqual(Slot.objects.get(pk=self.slot.pk).remaining, 0)  # never publicly bookable
        self.assertEqual(WaitlistEntry.objects.get(student=self.b).state, "promoted")
        self.assertEqual(WaitlistEntry.objects.get(student=self.c).state, "waiting")
        self.assertTrue(Event.objects.filter(type="PROMOTED_FROM_WAITLIST", appointment_id=promoted.id).exists())

    def test_a_waiting_student_with_a_conflict_is_skipped_and_keeps_their_place(self):
        waitlist.join(self.b.id, self.slot.id)
        waitlist.join(self.c.id, self.slot.id)
        other_host = support.user("host2", "instructor")
        other = support.section(other_host, code="CSC 150")
        support.enroll(self.b, other)
        clash = support.slot(other, hour=self.slot.starts_at.astimezone().hour, minute=10)
        clash.starts_at, clash.ends_at = self.slot.starts_at, self.slot.ends_at
        clash.save()
        booking.book(self.b.id, clash.id)  # b now overlaps the waitlisted slot

        booking.cancel(self.first.id, self.a.id)
        self.assertEqual(Appointment.objects.get(slot=self.slot, state="confirmed").student_id, self.c.id)
        self.assertEqual(WaitlistEntry.objects.get(student=self.b, slot=self.slot).state, "waiting")
        skipped = Event.objects.get(type="PROMOTION_SKIPPED")
        self.assertEqual((skipped.payload["code"], skipped.payload["reason"]), ("E-3.3.7", "E-3.3.5"))


class EventLogAndNotificationTests(TestCase):
    def setUp(self):
        self.instructor = support.user("host", "instructor")
        self.section = support.section(self.instructor)
        self.student = support.user("stu")
        support.enroll(self.student, self.section)
        self.slot = support.slot(self.section)

    def test_the_database_rejects_updates_and_deletes_on_the_event_log(self):
        booking.book(self.student.id, self.slot.id)
        with self.assertRaises(DatabaseError), transaction.atomic():
            Event.objects.all().update(type="TAMPERED")
        with self.assertRaises(DatabaseError), transaction.atomic():
            Event.objects.all().delete()
        self.assertEqual(Event.objects.filter(type="BOOKED").count(), 1)

    def test_if_the_event_cannot_be_written_nothing_is_booked(self):
        with mock.patch.object(events, "append", side_effect=RuntimeError("log unavailable")):
            with self.assertRaises(RuntimeError):
                booking.book(self.student.id, self.slot.id)
        self.assertEqual(Appointment.objects.count(), 0)
        self.assertEqual(Slot.objects.get(pk=self.slot.pk).remaining, 1)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_worker_delivers_queued_mail_after_the_booking(self):
        booking.book(self.student.id, self.slot.id)
        self.assertEqual(len(mail.outbox), 0)  # nothing is sent inside the booking
        self.assertEqual(notifications.drain_once(), 2)
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(NotificationJob.objects.filter(state="sent").count(), 2)

    def test_a_mail_outage_does_not_affect_the_confirmed_booking(self):
        appointment = booking.book(self.student.id, self.slot.id)
        with mock.patch("app.worker.notifications.send_mail", side_effect=ConnectionError("mail provider down")):
            self.assertEqual(notifications.drain_once(), 0)
        self.assertEqual(Appointment.objects.get(pk=appointment.pk).state, "confirmed")
        job = NotificationJob.objects.first()
        self.assertEqual((job.state, job.attempts), ("queued", 1))  # kept for retry

    def test_no_show_is_recorded_without_penalty_and_private_notes_stay_private(self):
        past = support.slot(self.section, days_ahead=-1)
        appointment = Appointment.objects.create(slot=past, section=self.section, instructor=self.instructor,
                                                 student=self.student, starts_at=past.starts_at, ends_at=past.ends_at)
        session_context.add_note(appointment.id, self.instructor.id, "Struggling with recursion", shared=False)
        session_context.add_note(appointment.id, self.instructor.id, "Bring your laptop next time", shared=True)
        session_context.mark_no_show(appointment.id, self.instructor.id)
        self.assertEqual(Appointment.objects.get(pk=appointment.pk).state, "no_show")
        visible = session_context.shared_notes([appointment.id])[appointment.id]
        self.assertEqual([n.body for n in visible], ["Bring your laptop next time"])
        booking.book(self.student.id, self.slot.id)  # still allowed to book: no automatic penalty
        with self.assertRaises(PermissionError):
            session_context.add_note(appointment.id, self.student.id, "x")
