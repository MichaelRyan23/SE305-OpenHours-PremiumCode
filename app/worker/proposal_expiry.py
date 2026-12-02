"""Releases reschedule offers nobody answered (ADR-007)."""
from app.business.synchronization import proposals


def sweep():
    return proposals.expire_due()
