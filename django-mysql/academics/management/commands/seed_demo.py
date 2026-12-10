from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from academics.seeding import seed_demo


class Command(BaseCommand):
    help = "Create a reproducible demo dataset (people, courses, grades, attendance)."

    def add_arguments(self, parser):
        parser.add_argument("--students", type=int, default=60)
        parser.add_argument("--teachers", type=int, default=8)
        parser.add_argument("--courses", type=int, default=20)
        parser.add_argument(
            "--seed", type=int, default=42, help="Random seed (same seed, same data)."
        )

    def handle(self, *args, **options):
        try:
            with transaction.atomic():
                counts = seed_demo(
                    students=options["students"],
                    teachers=options["teachers"],
                    courses=options["courses"],
                    seed=options["seed"],
                )
        except ValueError as error:
            raise CommandError(str(error)) from error
        for name, number in counts.items():
            self.stdout.write(f"{name}: {number}")
