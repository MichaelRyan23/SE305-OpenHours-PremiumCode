"""The second engineering challenge: an instructor changes availability after bookings exist."""
from datetime import time, timedelta

from django.test import TestCase

from app.business.booking import service as booking
from app.business.synchronization import proposals
from app.business.synchronization import service as sync
from app.business.synchronization.service import CANCEL, KEEP, RESCHEDULE, Change
from app.persistence.models import Appointment, AvailabilityRule, Event, RescheduleProposal, Slot
from app.persistence.repositories import scheduling
from app.shared.errors import DomainError
from app.shared.time import combine_local, local, now
from tests import support

TUESDAY = 1


class AvailabilityChangeTests(TestCase):
    def setUp(self):
        self.instructor = support.user("host", "instructor")
        self.section = support.section(self.instructor)
        self.early, self.mid, self.late, self.extra = (support.user(n) for n in ("early", "mid", "late", "extra"))
        for student in (self.early, self.mid, self.late, self.extra):
            support.enroll(student, self.section)
        self.rule = support.rule(self.section, TUESDAY, time(13, 0), time(15, 0))  # Tue 1:00 to 3:00, 20 minute slots
        self.day = local(now()).date() + timedelta(days=support.next_weekday_offset(TUESDAY))
        self.a_early = self.book(self.early, time(13, 0))
        self.a_mid = self.book(self.mid, time(13, 40))
        self.a_late = self.book(self.late, time(14, 20))
        self.change = Change(day_of_week=TUESDAY, start_time=time(14, 0), end_time=time(16, 0))  # move to 2:00 to 4:00

    def at(self, clock):
        return combine_local(self.day, clock)

    def book(self, student, clock):
        return booking.book(student.id, scheduling.open_slot_at(self.instructor.id, self.at(clock)).id)

    def state(self, appointment):
        return Appointment.objects.get(pk=appointment.pk)

    def test_preview_lists_affected_and_covered_appointments_and_writes_nothing(self):
        events_before = Event.objects.count()
        preview = sync.preview(self.rule.id, self.change)
        self.assertEqual([i.appointment.id for i in preview.affected], [self.a_early.id, self.a_mid.id])
        self.assertEqual([i.appointment.id for i in preview.impacts if i.covered], [self.a_late.id])
        self.assertIn(self.at(time(14, 40)), preview.affected[0].candidates)
        self.assertNotIn(self.at(time(14, 20)), preview.affected[0].candidates)  # that slot is full
        self.assertEqual(Event.objects.count(), events_before)
        self.assertEqual(AvailabilityRule.objects.get(pk=self.rule.pk).start_time, time(13, 0))

    def test_change_is_blocked_while_any_affected_appointment_is_unresolved(self):
        preview = sync.preview(self.rule.id, self.change)
        with self.assertRaises(DomainError) as raised:
            sync.apply(self.rule.id, self.change, {self.a_early.id: (KEEP, None)}, preview.fingerprint, self.instructor.id)
        self.assertEqual(raised.exception.code, "E-3.4.1")
        self.assertEqual(AvailabilityRule.objects.get(pk=self.rule.pk).version, 1)  # nothing was half applied

    def test_a_stale_preview_is_rejected(self):
        preview = sync.preview(self.rule.id, self.change)
        self.book(self.extra, time(13, 20))  # a new booking arrives after the preview was shown
        resolutions = {self.a_early.id: (KEEP, None), self.a_mid.id: (KEEP, None)}
        with self.assertRaises(DomainError) as raised:
            sync.apply(self.rule.id, self.change, resolutions, preview.fingerprint, self.instructor.id)
        self.assertEqual(raised.exception.code, "E-3.4.5")

    def apply_mixed(self):
        preview = sync.preview(self.rule.id, self.change)
        resolutions = {self.a_early.id: (KEEP, None), self.a_mid.id: (RESCHEDULE, self.at(time(14, 40)))}
        sync.apply(self.rule.id, self.change, resolutions, preview.fingerprint, self.instructor.id)

    def test_keep_reschedule_and_untouched_appointments_all_survive_the_change(self):
        self.apply_mixed()
        rule = AvailabilityRule.objects.get(pk=self.rule.pk)
        self.assertEqual((rule.start_time, rule.end_time, rule.version), (time(14, 0), time(16, 0), 2))

        kept = self.state(self.a_early)  # still confirmed, at its own time, flagged as an exception
        self.assertEqual((kept.state, kept.starts_at, kept.outside_availability), ("confirmed", self.at(time(13, 0)), True))
        self.assertEqual(kept.slot.status, "closed")

        offered = self.state(self.a_mid)  # unchanged until the student answers
        self.assertEqual((offered.state, offered.starts_at), ("confirmed", self.at(time(13, 40))))
        proposal = RescheduleProposal.objects.get(appointment=offered)
        self.assertEqual((proposal.state, proposal.proposed_slot.starts_at), ("pending", self.at(time(14, 40))))
        self.assertEqual(proposal.proposed_slot.remaining, 0)  # the seat is held

        untouched = self.state(self.a_late)
        self.assertEqual((untouched.state, untouched.outside_availability), ("confirmed", False))

        open_times = set(Slot.objects.filter(rule=rule, status="open").values_list("starts_at", flat=True))
        self.assertNotIn(self.at(time(13, 20)), open_times)  # the old 1:00 to 2:00 slots are gone
        self.assertIn(self.at(time(15, 40)), open_times)     # the new 3:00 to 4:00 slots exist
        for event_type in ("RULE_CHANGED", "KEPT_AS_EXCEPTION", "RESCHEDULE_OFFERED"):
            self.assertTrue(Event.objects.filter(type=event_type).exists(), event_type)

    def test_accepting_an_offer_moves_the_appointment(self):
        self.apply_mixed()
        proposal = RescheduleProposal.objects.get(appointment=self.a_mid)
        proposals.accept(proposal.id, self.mid.id)
        moved = self.state(self.a_mid)
        self.assertEqual((moved.starts_at, moved.outside_availability), (self.at(time(14, 40)), False))
        self.assertEqual(RescheduleProposal.objects.get(pk=proposal.pk).state, "accepted")
        self.assertTrue(Event.objects.filter(type="RESCHEDULED", appointment_id=moved.id).exists())

    def test_an_unanswered_offer_expires_releases_the_seat_and_keeps_the_original(self):
        self.apply_mixed()
        proposal = RescheduleProposal.objects.get(appointment=self.a_mid)
        self.assertEqual(proposals.expire_due(), 0)  # not due yet
        RescheduleProposal.objects.filter(pk=proposal.pk).update(expires_at=now() - timedelta(minutes=1))
        self.assertEqual(proposals.expire_due(), 1)
        self.assertEqual(Slot.objects.get(pk=proposal.proposed_slot_id).remaining, 1)  # back to general availability
        original = self.state(self.a_mid)
        self.assertEqual((original.state, original.starts_at, original.outside_availability),
                         ("confirmed", self.at(time(13, 40)), True))
        expired = Event.objects.get(type="RESCHEDULE_EXPIRED")
        self.assertEqual(expired.payload["code"], "E-3.4.3")
        with self.assertRaises(DomainError):
            proposals.accept(proposal.id, self.mid.id)

    def test_removing_a_rule_cannot_delete_an_appointment(self):
        remove = Change(remove=True)
        preview = sync.preview(self.rule.id, remove)
        self.assertEqual(len(preview.affected), 3)
        resolutions = {self.a_early.id: (KEEP, None), self.a_mid.id: (CANCEL, None), self.a_late.id: (KEEP, None)}
        sync.apply(self.rule.id, remove, resolutions, preview.fingerprint, self.instructor.id)
        self.assertFalse(AvailabilityRule.objects.get(pk=self.rule.pk).active)
        self.assertEqual(Slot.objects.filter(status="open").count(), 0)
        self.assertEqual(Appointment.objects.count(), 3)  # every appointment still exists
        self.assertEqual(self.state(self.a_early).state, "confirmed")
        self.assertEqual(self.state(self.a_mid).state, "cancelled")
        self.assertTrue(Event.objects.filter(type="CANCELLED", appointment_id=self.a_mid.id).exists())
