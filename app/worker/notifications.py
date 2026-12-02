"""Delivers queued notifications. Runs in its own process, outside every booking transaction (ADR-005).

A mail failure here leaves the message queued for retry. It cannot touch the
booking, which committed before this code ever ran (NFR-2, E-3.3.8).
"""
import logging

from django.conf import settings
from django.core.mail import send_mail

from app.persistence import notification_queue
from app.persistence import transactions as tx

log = logging.getLogger("openhours.worker")


def drain_once(limit=20):
    sent = 0
    with tx.atomic():
        for job in notification_queue.claim_batch(limit):
            try:
                send_mail(job.subject, job.body, settings.DEFAULT_FROM_EMAIL, [job.recipient.email])
            except Exception as exc:  # the provider is the least reliable thing we depend on
                log.warning("E-3.3.8 notification %s failed: %s", job.id, exc)
                notification_queue.mark_failed_attempt(job, exc)
            else:
                notification_queue.mark_sent(job)
                sent += 1
    return sent
