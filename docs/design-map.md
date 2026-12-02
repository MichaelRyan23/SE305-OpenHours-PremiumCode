# From the Design Document to the code

Where each part of the design lives. Paths are relative to the project folder.

## Architecture decision records

| Decision | Where it is implemented | Test that checks it |
| --- | --- | --- |
| ADR-001 One application, not several services | The whole project is one Django application. `deploy/container/Dockerfile` builds one image. | |
| ADR-002 PostgreSQL as the database | `config/settings.py`, `app/persistence/` | All tests run on PostgreSQL |
| ADR-003 Row lock plus a uniqueness constraint | Lock: `book()` in `app/business/booking/service.py`, `lock_slot()` in `app/persistence/repositories/scheduling.py`. Constraints: `Slot` and `Appointment` in `app/persistence/models.py`. | `tests/concurrency/test_booking_race.py` |
| ADR-004 Append-only event log | `append()` in `app/persistence/repositories/events.py`, called inside each transaction. Trigger in `app/persistence/migrations/0002_event_append_only.py`. | `tests/integration/test_waitlist_and_log.py` |
| ADR-005 Notifications outside the booking transaction | Queued by `app/business/notification_contracts/`, stored by `app/persistence/notification_queue/`, sent by `app/worker/notifications.py`. | `test_a_mail_outage_does_not_affect_the_confirmed_booking` |
| ADR-006 Waitlist promotion inside the releasing transaction | `cancel_locked()` in `app/business/booking/service.py` calls `promote_next()` in `app/business/waitlist/`. | `test_cancellation_promotes_the_first_waiting_student_in_the_same_transaction` |
| ADR-007 Reschedule offers expire | `app/business/synchronization/proposals.py`, swept by `app/worker/proposal_expiry.py`. | `test_an_unanswered_offer_expires_releases_the_seat_and_keeps_the_original` |
| ADR-008 Appointments are separate from availability rules | `Appointment` stores its own `starts_at` and `ends_at` in `app/persistence/models.py`. | `test_removing_a_rule_cannot_delete_an_appointment` |
| ADR-009 Render for hosting | `deploy/render/render.yaml`. Nothing in `app/` refers to a host. | |

## The 4+1 views

| View | In the code |
| --- | --- |
| Logical (class diagram) | `app/persistence/models.py` has the same classes: User, Course, Section, Enrollment, AvailabilityRule, Slot, Appointment, WaitlistEntry, RescheduleProposal, SessionNote, Event. |
| Process (booking sequence) | `book()` in `app/business/booking/service.py` follows the sequence diagram step by step: eligibility outside the transaction, then lock, read, write, event, queue, commit. |
| Development (repository structure) | `app/presentation`, `app/business`, `app/persistence`, `app/worker`, `app/shared`. |
| Physical (deployment) | `docker-compose.yml` runs the same image in two roles, web and worker, next to PostgreSQL. |
| Scenarios | S1: `tests/concurrency/`. S2: `tests/synchronization/`. S3: the waitlist tests in `tests/integration/`. |

## Exception codes

Defined in `app/shared/errors.py`.

| Code | Name | Raised when |
| --- | --- | --- |
| E-3.3.1 | SLOT_TAKEN | The slot has no seat left. The waitlist is offered. |
| E-3.3.2 | NOT_ENROLLED | The student is not enrolled in the section. |
| E-3.3.3 | WINDOW_CLOSED | The slot is in the past or beyond the booking window. |
| E-3.3.4 | LIMIT_EXCEEDED | The weekly limit for the section is reached. |
| E-3.3.5 | OVERLAP | The student has another appointment at that time. |
| E-3.3.6 | LOCK_TIMEOUT | The slot lock did not arrive in time. Nothing is written. |
| E-3.3.7 | PROMOTION_SKIPPED | A waitlisted student has a conflict and keeps their place. |
| E-3.3.8 | NOTIFICATION_FAILED | Mail delivery failed. The booking is not affected. |
| E-3.4.1 | UNRESOLVED_APPOINTMENTS | An availability change was applied without an outcome for every affected appointment. |
| E-3.4.3 | PROPOSAL_EXPIRED | A reschedule offer passed its deadline. |
| E-3.4.5 | STALE_PREVIEW | The rule or its bookings changed after the preview was shown. |
| E-3.4.6 | LOG_WRITE_FAILED | The event could not be recorded, so the change was rolled back. |

## Layer rules

- `app/presentation` imports from `app/business` only. The one exception is `presentation/administration/admin_site.py`, because Django's administration site is configured directly from the tables.
- `app/business` asks `app/persistence` for transactions, locks and queries. It contains no SQL.
- `app/worker` has no web address. It reads the queue and sends.
