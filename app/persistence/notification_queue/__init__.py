"""The durable notification queue (an outbox table in PostgreSQL)."""
from datetime import timedelta

from django.utils import timezone

from app.persistence.models import NotificationJob

MAX_ATTEMPTS = 5


def enqueue(recipient_id, kind, subject, body):
    """Insert a queued message. Call it inside the business transaction so the message cannot be lost."""
    return NotificationJob.objects.create(recipient_id=recipient_id, kind=kind, subject=subject, body=body)


def claim_batch(limit=20):
    """Lock a batch of due messages. SKIP LOCKED lets several workers run without sending anything twice."""
    return list(
        NotificationJob.objects.select_for_update(skip_locked=True)
        .filter(state=NotificationJob.State.QUEUED, next_attempt_at__lte=timezone.now())
        .select_related("recipient")
        .order_by("created_at")[:limit]
    )


def mark_sent(job):
    job.state = NotificationJob.State.SENT
    job.sent_at = timezone.now()
    job.attempts += 1
    job.save(update_fields=["state", "sent_at", "attempts"])


def mark_failed_attempt(job, error):
    job.attempts += 1
    job.last_error = str(error)[:500]
    if job.attempts >= MAX_ATTEMPTS:
        job.state = NotificationJob.State.FAILED
    else:
        job.next_attempt_at = timezone.now() + timedelta(seconds=30 * 2 ** job.attempts)  # backoff
    job.save(update_fields=["attempts", "last_error", "state", "next_attempt_at"])


def recent_for(recipient_id, limit=10):
    return NotificationJob.objects.filter(recipient_id=recipient_id)[:limit]


def recent(limit=50):
    return NotificationJob.objects.select_related("recipient")[:limit]
