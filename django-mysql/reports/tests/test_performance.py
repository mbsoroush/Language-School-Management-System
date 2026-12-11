import datetime
import io

import pytest
from django.core.management import call_command
from django.db import connection

from academics.seeding import seed_demo

TODAY = datetime.date(2026, 6, 1)


def index_names(table):
    with connection.cursor() as cursor:
        return set(connection.introspection.get_constraints(cursor, table))


def test_declared_indexes_exist_in_the_database(db):
    assert "session_date_idx" in index_names("attendance_classsession")
    assert "person_name_idx" in index_names("people_person")


@pytest.mark.skipif(connection.vendor != "mysql", reason="uses EXPLAIN ANALYZE")
@pytest.mark.django_db(transaction=True)  # the command runs DDL, which commits in MySQL
def test_perf_demo_runs_and_puts_the_indexes_back(db):
    seed_demo(students=30, teachers=5, courses=10, seed=5, today=TODAY)
    output = io.StringIO()
    call_command("perf_demo", "--courses", "5", stdout=output)
    text = output.getvalue()
    assert "same result: True" in text
    assert "without index" in text
    assert "session_date_idx" in index_names("attendance_classsession")
    assert "person_name_idx" in index_names("people_person")
