import datetime

import pytest

from academics.models import Course, Enrollment
from academics.seeding import seed_demo
from attendance.models import ClassSession, StudentAttendance
from people.models import Person

TODAY = datetime.date(2026, 6, 1)


def test_seed_creates_consistent_data(db):
    counts = seed_demo(students=30, teachers=5, courses=10, seed=1, today=TODAY)
    assert counts["students"] == 30
    assert counts["courses"] == Course.objects.count() == 10
    assert Enrollment.objects.count() == counts["enrollments"] > 0
    assert StudentAttendance.objects.count() == counts["attendance"] > 0
    assert Person.objects.count() == 35


def test_courses_never_exceed_capacity(db):
    seed_demo(students=30, teachers=5, courses=10, seed=2, today=TODAY)
    for course in Course.objects.prefetch_related("enrollments"):
        assert course.enrollments.count() <= course.capacity


def test_grades_only_for_finished_courses(db):
    seed_demo(students=30, teachers=5, courses=15, seed=3, today=TODAY)
    for enrollment in Enrollment.objects.select_related("course"):
        finished = enrollment.course.end_date < TODAY
        assert (enrollment.grade is not None) == finished


def test_sessions_are_never_in_the_future(db):
    seed_demo(students=30, teachers=5, courses=15, seed=4, today=TODAY)
    assert not ClassSession.objects.filter(date__gt=TODAY).exists()


def test_only_enrolled_students_have_attendance(db):
    seed_demo(students=30, teachers=5, courses=10, seed=5, today=TODAY)
    for row in StudentAttendance.objects.select_related("session")[:200]:
        assert Enrollment.objects.filter(
            course_id=row.session.course_id, student=row.student
        ).exists()


def test_same_seed_gives_same_data(db):
    seed_demo(students=10, teachers=3, courses=4, seed=7, today=TODAY)
    first = sorted(Person.objects.values_list("national_id", flat=True))
    Person.objects.all()  # evaluated
    from django.core.management import call_command

    call_command("flush", interactive=False, verbosity=0)
    seed_demo(students=10, teachers=3, courses=4, seed=7, today=TODAY)
    assert sorted(Person.objects.values_list("national_id", flat=True)) == first


def test_refuses_to_run_twice(db):
    seed_demo(students=5, teachers=2, courses=2, seed=1, today=TODAY)
    with pytest.raises(ValueError, match="already exists"):
        seed_demo(students=5, teachers=2, courses=2, seed=1, today=TODAY)
