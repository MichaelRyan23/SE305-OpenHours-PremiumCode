"""Transaction boundaries and row locks.

The business layer asks for a transaction here; it never writes SQL. One
business operation (book a slot, apply an availability change) maps to
exactly one transaction.
"""
from django.conf import settings
from django.db import IntegrityError, OperationalError, connection, transaction

atomic = transaction.atomic
on_commit = transaction.on_commit

LOCK_NOT_AVAILABLE = "55P03"

__all__ = ["atomic", "on_commit", "IntegrityError", "OperationalError", "bound_lock_wait", "is_lock_timeout", "warm_connection", "release_connection"]


def bound_lock_wait(milliseconds=None):
    """Limit how long this transaction waits for a row lock. Must be called inside atomic()."""
    ms = int(milliseconds if milliseconds is not None else settings.LOCK_TIMEOUT_MS)
    with connection.cursor() as cursor:
        cursor.execute(f"SET LOCAL lock_timeout = '{ms}ms'")


def is_lock_timeout(exc):
    cause = getattr(exc, "__cause__", None)
    return isinstance(exc, OperationalError) and getattr(cause, "sqlstate", None) == LOCK_NOT_AVAILABLE


def warm_connection():
    """Open this thread's database connection now, so connecting is not part of a timed race."""
    connection.ensure_connection()


def release_connection():
    """Close this thread's database connection (used by threads the race test starts)."""
    connection.close()
