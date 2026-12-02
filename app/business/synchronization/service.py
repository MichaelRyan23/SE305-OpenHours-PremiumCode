"""Availability changes after bookings exist (W3.5).

This is the second engineering challenge. An instructor edits or removes a
rule that already has confirmed appointments under it. The rule and the
appointments are separate objects (ADR-008), so nothing is lost silently:

    preview()  lists every confirmed appointment the change would affect.
               Nothing is written.
    apply()    one transaction: change the rule, retire the slots it no
               longer covers, generate the new ones, and give every affected
               appointment an explicit outcome (keep, reschedule or cancel),
               each with its event. Any failure rolls all of it back.
"""
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta

from app.business import availability
from app.business import notification_contracts as notify
from app.business import waitlist
from app.business.booking import service as booking
from app.business.synchronization import proposals
from app.persistence import transactions as tx
from app.persistence.repositories import events, scheduling
from app.shared.errors import DomainError
from app.shared.time import combine_local, local, now

KEEP, RESCHEDULE, CANCEL = "keep", "reschedule", "cancel"


@dataclass(frozen=True)
class Change:
    remove: bool = False
    day_of_week: int = 0
    start_time: time = time(0, 0)
    end_time: time = time(0, 0)

    def covers(self, starts_at, ends_at):
        if self.remove:
            return False
        start, end = local(starts_at), local(ends_at)
        return (start.weekday() == self.day_of_week and start.date() == end.date()
                and self.start_time <= start.time() and end.time() <= self.end_time)


@dataclass
class Impact:
    appointment: object
    covered: bool
    candidates: list = field(default_factory=list)  # start times that could be offered instead


@dataclass
class Preview:
    rule: object
    change: Change
    impacts: list
    fingerprint: str

    @property
    def affected(self):
        return [i for i in self.impacts if not i.covered]


def preview(rule_id, change):
    """What would this change do to confirmed appointments? Read-only."""
    return _preview(scheduling.get_rule(rule_id), change)


def _preview(rule, change):
    current = now()
    appointments = list(scheduling.confirmed_for_rule(rule.id, current))
    impacts = []
    for appointment in appointments:
        covered = change.covers(appointment.starts_at, appointment.ends_at)
        impacts.append(Impact(appointment, covered, [] if covered else _candidates(rule, change, appointment, current)))
    # The fingerprint ties a preview to the exact rule version and bookings it was computed from.
    fingerprint = f"v{rule.version}:" + ",".join(str(a.id) for a in appointments)
    return Preview(rule, change, impacts, fingerprint)


def _candidates(rule, change, appointment, current, limit=8):
    """Times the instructor could offer instead: slots of the changed rule, plus open slots of their other rules."""
    day0 = max(local(appointment.starts_at).date(), local(current).date())
    window_start = combine_local(day0, datetime.min.time())
    window_end = window_start + timedelta(days=7)
    times = set()
    if not change.remove:
        for offset in range(7):
            day = day0 + timedelta(days=offset)
            if day.weekday() != change.day_of_week:
                continue
            for clock in availability.slot_times(change.start_time, change.end_time, rule.slot_minutes):
                starts_at = combine_local(day, clock)
                existing = scheduling.open_slot_at(rule.instructor_id, starts_at)
                if starts_at > current and (existing is None or existing.remaining > 0):
                    times.add(starts_at)
    for slot in scheduling.open_slots_for_instructor(rule.instructor_id, rule.section_id, max(window_start, current), window_end):
        if slot.rule_id != rule.id and slot.remaining > 0:
            times.add(slot.starts_at)
    times.discard(appointment.starts_at)
    return sorted(times)[:limit]


def apply(rule_id, change, resolutions, fingerprint, actor_id):
    """Apply an availability change.

    resolutions maps appointment id -> (action, proposed_start or None) for
    every affected appointment.
    """
    with tx.atomic():
        tx.bound_lock_wait()
        rule = scheduling.lock_rule(rule_id)
        current_preview = _preview(rule, change)

        # E-3.4.5: the rule or its bookings changed since the instructor saw the preview.
        if current_preview.fingerprint != fingerprint:
            raise DomainError("E-3.4.5")

        # E-3.4.1: every affected appointment must have an explicit outcome.
        for impact in current_preview.affected:
            action, when = resolutions.get(impact.appointment.id, (None, None))
            if action not in (KEEP, RESCHEDULE, CANCEL) or (action == RESCHEDULE and when is None):
                raise DomainError("E-3.4.1")

        before = {"day": rule.day_name, "start": str(rule.start_time), "end": str(rule.end_time), "active": rule.active}
        if change.remove:
            rule.active = False
        else:
            rule.day_of_week, rule.start_time, rule.end_time = change.day_of_week, change.start_time, change.end_time
        rule.version += 1
        rule.save()
        after = {"day": rule.day_name, "start": str(rule.start_time), "end": str(rule.end_time), "active": rule.active}
        events.append("RULE_REMOVED" if change.remove else "RULE_CHANGED", actor_id=actor_id, rule_id=rule.id,
                      before=before, after=after, affected=[i.appointment.id for i in current_preview.affected])

        # Retire the slots the rule no longer covers. A slot with a booking or a held seat is closed,
        # not deleted, and detached from the rule: its appointments stay exactly where they are.
        for slot in scheduling.future_slots_of_rule(rule.id, now()).select_for_update():
            if change.covers(slot.starts_at, slot.ends_at):
                continue
            waitlist.close_for_slot(slot.id, actor_id)
            if scheduling.slot_has_activity(slot.id):
                slot.status, slot.rule = slot.Status.CLOSED, None
                slot.save(update_fields=["status", "rule"])
            else:
                slot.delete()

        availability.generate_slots(rule)

        for impact in current_preview.affected:
            action, when = resolutions[impact.appointment.id]
            appointment = scheduling.lock_appointment(impact.appointment.id)
            if action == KEEP:
                appointment.outside_availability = True
                appointment.save(update_fields=["outside_availability"])
                events.append("KEPT_AS_EXCEPTION", actor_id=actor_id, appointment_id=appointment.id, rule_id=rule.id)
                notify.kept_as_exception(appointment)
            elif action == CANCEL:
                booking.cancel_locked(appointment, actor_id, "The instructor's availability changed.")
            else:
                target = scheduling.open_slot_at(rule.instructor_id, when)
                if target is None:
                    raise DomainError("E-3.4.5", "A proposed time is no longer available. Review the new preview.")
                proposals.offer(appointment, target.id, actor_id)
        return rule
