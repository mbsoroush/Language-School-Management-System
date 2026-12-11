import datetime

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from academics.models import Course
from academics.seeding import seed_demo
from academics.selectors import course_rosters, course_rosters_naive

TODAY = datetime.date(2026, 6, 1)


@pytest.fixture
def demo(db):
    seed_demo(students=30, teachers=5, courses=8, seed=3, today=TODAY)


def test_both_versions_return_the_same_rosters(demo):
    assert course_rosters_naive() == course_rosters()


def test_optimised_version_uses_two_queries(demo, django_assert_num_queries):
    with django_assert_num_queries(2):
        course_rosters()


def test_naive_version_needs_many_more_queries(demo):
    with CaptureQueriesContext(connection) as naive:
        course_rosters_naive()
    courses = Course.objects.count()
    assert len(naive) > 10 * courses  # grows with the data


def test_optimised_query_count_does_not_grow_with_the_data(db, django_assert_num_queries):
    seed_demo(students=60, teachers=6, courses=30, seed=4, today=TODAY)
    with django_assert_num_queries(2):  # same count as with 8 courses
        course_rosters()


def test_limit_applies_to_both_versions(demo):
    assert len(course_rosters(limit=3)) == len(course_rosters_naive(limit=3)) == 3
