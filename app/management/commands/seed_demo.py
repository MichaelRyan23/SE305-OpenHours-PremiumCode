from django.core.management.base import BaseCommand

from app.business.administration import demo_data


class Command(BaseCommand):
    help = "Load the synthetic demo data. Safe to run twice; use --reset to wipe and reload."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true")

    def handle(self, *args, **options):
        created = demo_data.reset() if options["reset"] else demo_data.seed()
        self.stdout.write("Demo data loaded." if created else "Demo data already present; nothing changed.")
        self.stdout.write(f"Every demo account uses the password: {demo_data.DEMO_PASSWORD}")
