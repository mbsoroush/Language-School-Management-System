from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError

from reports.queries import REPORTS


class Command(BaseCommand):
    help = "Print a report, computed either with the Django ORM or with raw SQL."

    def add_arguments(self, parser):
        parser.add_argument("name", choices=sorted(REPORTS))
        parser.add_argument("--engine", choices=["orm", "sql"], default="orm")
        parser.add_argument("--limit", type=int, default=15, help="Rows to print (0 = all).")

    def handle(self, *args, **options):
        orm_version, sql_version = REPORTS[options["name"]]
        rows = (orm_version if options["engine"] == "orm" else sql_version)()
        if not rows:
            raise CommandError("The report is empty. Run `python manage.py seed_demo` first.")
        columns = list(rows[0])
        shown = rows if options["limit"] == 0 else rows[: options["limit"]]
        cells = [[_format(row[column]) for column in columns] for row in shown]
        widths = [
            max(len(column), *(len(line[i]) for line in cells)) for i, column in enumerate(columns)
        ]
        self.stdout.write("  ".join(column.ljust(widths[i]) for i, column in enumerate(columns)))
        self.stdout.write("  ".join("-" * width for width in widths))
        for line in cells:
            self.stdout.write("  ".join(value.ljust(widths[i]) for i, value in enumerate(line)))
        self.stdout.write(f"\n{len(shown)} of {len(rows)} rows ({options['engine']})")


def _format(value):
    if value is None:
        return "-"
    if isinstance(value, float | Decimal):
        return f"{float(value):.2f}"
    return str(value)
