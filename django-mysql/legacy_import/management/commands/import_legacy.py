from django.core.management.base import BaseCommand
from django.db import connections, transaction

from legacy_import.loader import extract_legacy, load_legacy


class Command(BaseCommand):
    help = "Import the original course-project data from the 'legacy' database."

    def add_arguments(self, parser):
        parser.add_argument(
            "--database", default="legacy", help="Database alias to read from (default: legacy)."
        )
        parser.add_argument(
            "--dry-run", action="store_true", help="Run the whole import, then roll it back."
        )

    def handle(self, *args, **options):
        data = extract_legacy(connections[options["database"]])
        with transaction.atomic():
            report = load_legacy(data)
            if options["dry_run"]:
                transaction.set_rollback(True)
        self.stdout.write(report.summary())
        if options["dry_run"]:
            self.stdout.write(self.style.WARNING("Dry run: nothing was saved."))
