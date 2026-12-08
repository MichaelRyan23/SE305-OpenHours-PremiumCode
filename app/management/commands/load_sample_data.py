from django.core.management.base import BaseCommand

from app.business.administration import sample_data


class Command(BaseCommand):
    help = "Load the synthetic sample data. Safe to run twice; use --reset to erase everything and load it again."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Erase all data first.")

    def handle(self, *args, **options):
        created = sample_data.reset() if options["reset"] else sample_data.seed()
        self.stdout.write("Sample data loaded." if created else "Sample data already present; nothing changed.")
        self.stdout.write(f"Every sample account uses the password: {sample_data.SAMPLE_PASSWORD}")
