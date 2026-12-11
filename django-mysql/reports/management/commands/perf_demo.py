"""Measure the N+1 problem and the effect of indexes on the current data.

Run `python manage.py seed_demo --scale 25` first so the tables are big enough for the
differences to show. The command leaves the database exactly as it found it.
"""

import datetime
import statistics
import time

from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.test.utils import CaptureQueriesContext

from academics.selectors import course_rosters, course_rosters_naive
from attendance.models import ClassSession, StudentAttendance
from people.models import Person

RUNS = 7


def median_ms(make_queryset):
    """Median wall-clock time of fetching the result, in milliseconds."""
    list(make_queryset())  # warm-up: fill the buffer pool and the query cache of the plan
    timings = []
    for _ in range(RUNS):
        started = time.perf_counter()
        list(make_queryset())
        timings.append((time.perf_counter() - started) * 1000)
    return statistics.median(timings)


def plan(queryset, lines=5):
    text = queryset.explain(analyze=True)
    shown = [line.rstrip()[:140] for line in text.splitlines()[:lines]]
    return "\n".join("    " + line for line in shown)


def refresh_statistics(*models):
    """Make MySQL re-read table statistics, which lag behind after bulk loads and DDL.

    Without this the optimizer may believe a table has a handful of rows and ignore a
    new index, so every measurement below starts with fresh statistics.
    """
    with connection.cursor() as cursor:
        for model in models:
            cursor.execute(f"ANALYZE TABLE `{model._meta.db_table}`")
            cursor.fetchall()


class Command(BaseCommand):
    help = "Show query counts (N+1) and EXPLAIN ANALYZE plans with and without indexes."

    def add_arguments(self, parser):
        parser.add_argument("--courses", type=int, default=50, help="Courses in the N+1 test.")

    def handle(self, *args, **options):
        if connection.vendor != "mysql":
            raise CommandError("This command needs MySQL (it uses EXPLAIN ANALYZE).")
        self.n_plus_one(options["courses"])
        self.indexes()

    # ---- N+1 ---------------------------------------------------------------------------

    def n_plus_one(self, courses):
        self.stdout.write(self.style.MIGRATE_HEADING(f"\nN+1: rosters of {courses} courses"))
        results = {}
        for label, function in (("naive", course_rosters_naive), ("optimised", course_rosters)):
            with CaptureQueriesContext(connection) as queries:
                started = time.perf_counter()
                rows = function(limit=courses)
                elapsed = (time.perf_counter() - started) * 1000
            results[label] = rows
            self.stdout.write(f"  {label:10} {len(queries):6} queries {elapsed:9.1f} ms")
        same = results["naive"] == results["optimised"]
        self.stdout.write(f"  same result: {same}")

    # ---- indexes -----------------------------------------------------------------------

    def indexes(self):
        sessions = list(ClassSession.objects.order_by("date").values_list("date", flat=True))
        if not sessions or not Person.objects.exists():
            raise CommandError("No data. Run `python manage.py seed_demo --scale 25` first.")
        start = sessions[len(sessions) // 2]
        window = (start, start + datetime.timedelta(days=13))
        prefix = Person.objects.order_by("pk").values_list("last_name", flat=True)[0][:4]

        scenarios = [
            (
                f"attendance in a two-week window ({window[0]} to {window[1]})",
                ClassSession,
                (ClassSession, StudentAttendance),
                "session_date_idx",
                lambda: StudentAttendance.objects.filter(session__date__range=window).values_list(
                    "pk", flat=True
                ),
            ),
            (
                f"people whose last name starts with {prefix!r}, sorted by name",
                Person,
                (Person,),
                "person_name_idx",
                lambda: Person.objects.filter(last_name__istartswith=prefix).values_list(
                    "pk", flat=True
                ),
            ),
        ]
        for title, model, tables, index_name, make_queryset in scenarios:
            self.compare_index(title, model, tables, index_name, make_queryset)

    def compare_index(self, title, model, tables, index_name, make_queryset):
        self.stdout.write(self.style.MIGRATE_HEADING(f"\nIndex: {title}"))
        index = next((i for i in model._meta.indexes if i.name == index_name), None)
        with connection.cursor() as cursor:
            present = index_name in connection.introspection.get_constraints(
                cursor, model._meta.db_table
            )
        if index is None or not present:
            raise CommandError(f"Index {index_name} is missing. Run `python manage.py migrate`.")

        rows = len(make_queryset())
        with connection.schema_editor() as editor:
            editor.remove_index(model, index)
        refresh_statistics(*tables)
        try:
            without_ms = median_ms(make_queryset)
            without_plan = plan(make_queryset())
        finally:  # always put the index back, whatever happens above
            with connection.schema_editor() as editor:
                editor.add_index(model, index)
        refresh_statistics(*tables)
        with_ms = median_ms(make_queryset)
        with_plan = plan(make_queryset())

        self.stdout.write(f"  rows returned: {rows}")
        self.stdout.write(f"  without index: {without_ms:8.2f} ms (median of {RUNS})")
        self.stdout.write(without_plan)
        self.stdout.write(f"  with index:    {with_ms:8.2f} ms (median of {RUNS})")
        self.stdout.write(with_plan)
