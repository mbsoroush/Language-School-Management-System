from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from academics.seeding import seed_demo


class Command(BaseCommand):
    help = "Create a reproducible demo dataset (people, courses, grades, attendance)."

    def add_arguments(self, parser):
        parser.add_argument("--scale", type=int, default=1, help="Multiply the default sizes.")
        parser.add_argument("--students", type=int, help="Default: 60 x scale.")
        parser.add_argument("--teachers", type=int, help="Default: 8 x scale.")
        parser.add_argument("--courses", type=int, help="Default: 20 x scale.")
        parser.add_argument(
            "--seed", type=int, default=42, help="Random seed (same seed, same data)."
        )

    def handle(self, *args, **options):
        try:
            with transaction.atomic():
                scale = options["scale"]
                counts = seed_demo(
                    students=options["students"] or 60 * scale,
                    teachers=options["teachers"] or 8 * scale,
                    courses=options["courses"] or 20 * scale,
                    seed=options["seed"],
                )
        except ValueError as error:
            raise CommandError(str(error)) from error
        for name, number in counts.items():
            self.stdout.write(f"{name}: {number}")
