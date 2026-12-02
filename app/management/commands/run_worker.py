import time

from django.core.management.base import BaseCommand

from app.worker import notifications, proposal_expiry


class Command(BaseCommand):
    help = "Run the notification worker: deliver queued mail and expire unanswered reschedule offers."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Process what is due and exit.")
        parser.add_argument("--interval", type=float, default=3.0, help="Seconds between passes.")

    def handle(self, *args, **options):
        self.stdout.write("Open Hours worker started.")
        while True:
            sent, expired = notifications.drain_once(), proposal_expiry.sweep()
            if sent or expired:
                self.stdout.write(f"sent {sent} notification(s), expired {expired} offer(s)")
            if options["once"]:
                return
            time.sleep(options["interval"])
