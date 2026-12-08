"""The concurrency test: many students request the same slot at the same instant.

run_safe() drives the real booking service. run_naive() drives a deliberately
wrong check-then-write with no lock, to show what the design prevents.
"""
import threading
import time
from datetime import timedelta

from app.business.administration import sample_data
from app.business.booking import service as booking
from app.persistence import transactions as tx
from app.persistence.repositories import maintenance
from app.persistence.repositories import scheduling
from app.shared.errors import DomainError
from app.shared.time import now


def _run_together(count, work):
    """Start `count` threads and release them all at the same moment."""
    barrier, results = threading.Barrier(count), [None] * count

    def runner(index):
        try:
            tx.warm_connection()
            barrier.wait(timeout=10)
            started = time.perf_counter()
            outcome = work(index)
            results[index] = {**outcome, "ms": round((time.perf_counter() - started) * 1000)}
        except Exception as exc:  # never lose a result
            results[index] = {"won": False, "outcome": f"error: {exc}", "ms": 0}
        finally:
            tx.release_connection()

    threads = [threading.Thread(target=runner, args=(i,)) for i in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return results


def run_safe(count=20, capacity=1):
    section, students = sample_data.race_fixture(count)
    maintenance.purge_section_schedule(section.id)
    starts_at = (now() + timedelta(days=1)).replace(second=0, microsecond=0)
    slot = scheduling.create_slot(section_id=section.id, instructor_id=section.instructor_id, starts_at=starts_at,
                                  ends_at=starts_at + timedelta(minutes=20), capacity=capacity, remaining=capacity)

    def work(index):
        try:
            booking.book(students[index].id, slot.id, "Concurrency test")
            return {"won": True, "outcome": "CONFIRMED"}
        except DomainError as refusal:
            return {"won": False, "outcome": f"{refusal.code} {refusal.name}"}

    results = _run_together(count, work)
    for student, result in zip(students, results):
        result["student"] = student.display_name
    final = scheduling.get_slot(slot.id)
    confirmed = scheduling.confirmed_on_slot(slot.id).count()
    return {
        "mode": "safe", "count": count, "capacity": capacity, "results": results,
        "confirmed": confirmed, "remaining": final.remaining,
        "winners": sum(1 for r in results if r["won"]),
    }


def run_naive(count=20, capacity=1):
    slot_id = maintenance.naive_new_slot(capacity)

    def work(index):
        won = maintenance.naive_book(slot_id, f"Race Student {index + 1:02d}")
        return {"won": won, "outcome": "CONFIRMED" if won else "refused"}

    results = _run_together(count, work)
    for index, result in enumerate(results):
        result["student"] = f"Race Student {index + 1:02d}"
    confirmed, remaining = maintenance.naive_outcome(slot_id)
    return {"mode": "naive", "count": count, "capacity": capacity, "results": results,
            "confirmed": confirmed, "remaining": remaining, "winners": sum(1 for r in results if r["won"])}
