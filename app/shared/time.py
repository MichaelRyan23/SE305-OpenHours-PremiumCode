from datetime import datetime, timedelta

from django.utils import timezone


def now():
    return timezone.now()


def local_tz():
    return timezone.get_current_timezone()


def local(dt):
    return timezone.localtime(dt)


def combine_local(day, clock):
    """A calendar date and a wall-clock time, as an aware datetime in the campus timezone."""
    return timezone.make_aware(datetime.combine(day, clock), local_tz())


def week_bounds(dt):
    """Monday 00:00 to the next Monday 00:00 (local) for the week containing dt."""
    d = local(dt).date()
    monday = d - timedelta(days=d.weekday())
    start = combine_local(monday, datetime.min.time())
    return start, start + timedelta(days=7)
