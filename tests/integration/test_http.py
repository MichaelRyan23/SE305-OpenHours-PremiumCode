"""The same flows through real HTTP requests, including server-side access control."""
from django.test import TestCase, override_settings
from django.urls import reverse

from app.business.booking import service as booking
from tests import support


class HttpFlowTests(TestCase):
    def setUp(self):
        self.instructor = support.user("host", "instructor")
        self.section = support.section(self.instructor)
        self.first, self.second = support.user("first"), support.user("second")
        for student in (self.first, self.second):
            support.enroll(student, self.section)
        self.slot = support.slot(self.section)

    def test_pages_require_sign_in(self):
        for name in ("student_dashboard", "book", "instructor_dashboard", "event_log", "demo_tools"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 302, name)

    def test_roles_are_enforced_on_the_server(self):
        self.client.force_login(self.first)
        for name in ("instructor_dashboard", "instructor_appointments", "event_log", "administration"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)
        self.client.force_login(self.instructor)
        self.assertEqual(self.client.get(reverse("book")).status_code, 403)

    def test_booking_then_a_named_refusal_with_a_waitlist_offer(self):
        self.client.force_login(self.first)
        response = self.client.post(reverse("book"), {"section": self.section.id, "slot": self.slot.id, "topic": "Homework"})
        self.assertRedirects(response, reverse("student_dashboard"))

        self.client.force_login(self.second)
        response = self.client.post(reverse("book"), {"section": self.section.id, "slot": self.slot.id, "topic": "Me too"})
        self.assertContains(response, "E-3.3.1 SLOT_TAKEN")
        self.assertContains(response, "Join the waitlist for this slot")
        self.client.post(reverse("waitlist_join"), {"slot": self.slot.id})
        self.assertContains(self.client.get(reverse("student_dashboard")), "Number 1 in line")

    def test_a_student_never_sees_another_students_name_topic_or_private_note(self):
        from app.business import session_context

        appointment = booking.book(self.first.id, self.slot.id, "My private topic about grades")
        session_context.add_note(appointment.id, self.instructor.id, "Private instructor remark")
        self.client.force_login(self.second)
        for name in ("student_dashboard", "book"):
            page = self.client.get(reverse(name), {"section": self.section.id}).content.decode()
            for secret in ("My private topic about grades", "Private instructor remark", "First"):
                self.assertNotIn(secret, page, name)
        # and cannot cancel or read someone else's appointment
        self.assertEqual(self.client.post(reverse("student_cancel", args=[appointment.id])).status_code, 404)
        self.assertEqual(self.client.get(reverse("appointment_history", args=[appointment.id])).status_code, 403)

    def test_calendar_feed_is_rfc5545_and_has_no_topic(self):
        booking.book(self.first.id, self.slot.id, "Secret topic")
        feed = self.client.get(reverse("calendar_feed", args=[self.first.calendar_token])).content.decode()
        self.assertTrue(feed.startswith("BEGIN:VCALENDAR\r\nVERSION:2.0"))
        self.assertIn("BEGIN:VEVENT", feed)
        self.assertNotIn("Secret topic", feed)

    @override_settings(DEMO_MODE=False)
    def test_demo_shortcuts_do_not_exist_outside_demo_mode(self):
        self.assertEqual(self.client.post(reverse("demo_login"), {"username": "first"}).status_code, 404)
        self.client.force_login(self.instructor)
        self.assertEqual(self.client.get(reverse("demo_tools")).status_code, 404)
        self.assertEqual(self.client.post(reverse("demo_reset")).status_code, 404)

    def test_passwords_are_stored_with_argon2id(self):
        self.first.set_password("a-long-password")
        self.assertTrue(self.first.password.startswith("argon2$argon2id$"))
