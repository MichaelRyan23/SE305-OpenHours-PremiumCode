"""Storage helpers used only by the demo tools (race test and data reset)."""
import time

from django.apps import apps
from django.db import connection

from app.persistence.models import Appointment, NaiveDemoBooking, NaiveDemoSlot, NotificationJob, Slot


def purge_section_schedule(section_id):
    Appointment.objects.filter(section_id=section_id).delete()
    Slot.objects.filter(section_id=section_id).delete()
    NotificationJob.objects.filter(recipient__username__startswith="race").delete()


def truncate_everything():
    tables = [m._meta.db_table for m in apps.get_app_config("app").get_models()] + ["django_session", "django_admin_log"]
    with connection.cursor() as cursor:
        cursor.execute("TRUNCATE TABLE " + ", ".join(f'"{t}"' for t in tables) + " RESTART IDENTITY CASCADE")


def naive_new_slot(capacity):
    NaiveDemoSlot.objects.all().delete()
    return NaiveDemoSlot.objects.create(remaining=capacity).id


def naive_book(slot_id, student_name):
    """Check, then write, with no lock and no constraint. This is the bug the real design prevents."""
    remaining = NaiveDemoSlot.objects.get(pk=slot_id).remaining  # read
    time.sleep(0.03)  # a little work between the read and the write, as real code has
    if remaining <= 0:
        return False
    NaiveDemoBooking.objects.create(slot_id=slot_id, student_name=student_name)  # write
    NaiveDemoSlot.objects.filter(pk=slot_id).update(remaining=remaining - 1)
    return True


def naive_outcome(slot_id):
    return NaiveDemoBooking.objects.filter(slot_id=slot_id).count(), NaiveDemoSlot.objects.get(pk=slot_id).remaining
