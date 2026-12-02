"""Availability rules and slot generation (W3.2)."""
from datetime import datetime, timedelta

from django.conf import settings

from app.persistence import transactions as tx
from app.persistence.repositories import events, scheduling
from app.shared.time import combine_local, local, now


def slot_times(start_time, end_time, slot_minutes):
    """Wall-clock start times of the slots that fit in a window."""
    times, cursor = [], datetime.combine(datetime.min, start_time)
    end = datetime.combine(datetime.min, end_time)
    step = timedelta(minutes=slot_minutes)
    while cursor + step <= end:
        times.append(cursor.time())
        cursor += step
    return times


def generate_slots(rule, horizon_days=None):
    """Create the bookable slots a rule produces, from now to the horizon. Existing slots are left alone."""
    if not rule.active:
        return 0
    horizon = horizon_days or settings.SLOT_HORIZON_DAYS
    current, created = now(), 0
    today = local(current).date()
    step = timedelta(minutes=rule.slot_minutes)
    for offset in range(horizon + 1):
        day = today + timedelta(days=offset)
        if day.weekday() != rule.day_of_week:
            continue
        for clock in slot_times(rule.start_time, rule.end_time, rule.slot_minutes):
            starts_at = combine_local(day, clock)
            if starts_at <= current or scheduling.open_slot_at(rule.instructor_id, starts_at):
                continue
            scheduling.create_slot(rule=rule, section_id=rule.section_id, instructor_id=rule.instructor_id,
                                   starts_at=starts_at, ends_at=starts_at + step,
                                   capacity=rule.capacity, remaining=rule.capacity)
            created += 1
    return created


def create_rule(instructor_id, section_id, day_of_week, start_time, end_time, slot_minutes, capacity, actor_id=None):
    with tx.atomic():
        rule = scheduling.create_rule(instructor_id=instructor_id, section_id=section_id, day_of_week=day_of_week,
                                      start_time=start_time, end_time=end_time, slot_minutes=slot_minutes, capacity=capacity)
        count = generate_slots(rule)
        events.append("RULE_CREATED", actor_id=actor_id or instructor_id, rule_id=rule.id, slots_generated=count,
                      day=rule.day_name, start=str(start_time), end=str(end_time))
        return rule


def extend_horizon(instructor_rules):
    with tx.atomic():
        return sum(generate_slots(rule) for rule in instructor_rules)


def bookable_days(section, limit=None):
    """Local dates in the booking window that have at least one open slot."""
    current = now()
    end = current + timedelta(days=section.booking_window_days)
    days = sorted({local(dt).date() for dt in scheduling.slot_dates(section.id, current, end)})
    return days[:limit] if limit else days


def slots_on(section, day):
    start = combine_local(day, datetime.min.time())
    current = now()
    return [s for s in scheduling.open_slots(section.id, max(start, current), start + timedelta(days=1))]


DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
get_rule = scheduling.get_rule
get_slot = scheduling.get_slot
rules_for_instructor = scheduling.rules_for_instructor
