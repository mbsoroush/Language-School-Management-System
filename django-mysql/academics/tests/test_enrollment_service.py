import datetime
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from django.db import connection, connections

from academics.models import Course, Enrollment
from academics.services import AlreadyEnrolled, CourseFull, _enroll, enroll_student
from people.models import Student

needs_mysql = pytest.mark.skipif(
    connection.vendor != "mysql", reason="row locking needs a real database server"
)


def make_students(make_person, count):
    return [
        Student.objects.create(person=make_person(), start_date=datetime.date(2024, 1, 1))
        for _ in range(count)
    ]


def make_course(language, capacity):
    return Course.objects.create(
        language=language,
        semester=1,
        start_date=datetime.date(2025, 1, 1),
        end_date=datetime.date(2025, 3, 1),
        number_of_sessions=12,
        capacity=capacity,
    )


def run_in_threads(jobs):
    """Run callables at the same moment, each in its own thread and database connection."""
    start = threading.Barrier(len(jobs))

    def worker(job):
        try:
            start.wait()
            return ("ok", job())
        except Exception as error:  # noqa: BLE001 - the tests inspect the error type
            return ("error", error)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        return list(pool.map(worker, jobs))


# ---- behaviour that does not need concurrency -------------------------------------------


def test_enroll_creates_an_enrollment(course, student):
    enrollment = enroll_student(course.pk, student.pk)
    assert enrollment.course_id == course.pk
    assert enrollment.grade is None


def test_enrolling_twice_is_rejected(course, student):
    enroll_student(course.pk, student.pk)
    with pytest.raises(AlreadyEnrolled):
        enroll_student(course.pk, student.pk)
    assert Enrollment.objects.count() == 1


def test_full_course_is_rejected_and_nothing_is_written(course, make_person):
    first, second, third = make_students(make_person, 3)  # capacity is 2
    enroll_student(course.pk, first.pk)
    enroll_student(course.pk, second.pk)
    with pytest.raises(CourseFull):
        enroll_student(course.pk, third.pk)
    assert Enrollment.objects.filter(course=course).count() == 2


# ---- concurrency (real MySQL) -----------------------------------------------------------


@needs_mysql
@pytest.mark.django_db(transaction=True)
def test_parallel_enrollments_never_exceed_capacity(language, make_person):
    students = make_students(make_person, 8)
    for _ in range(5):  # repeat with fresh courses to give a race plenty of chances
        course = make_course(language, capacity=3)
        results = run_in_threads(
            [lambda s=s, c=course: enroll_student(c.pk, s.pk) for s in students]
        )
        succeeded = [r for r in results if r[0] == "ok"]
        rejected = [r for r in results if r[0] == "error" and isinstance(r[1], CourseFull)]
        unexpected = [r for r in results if r[0] == "error" and not isinstance(r[1], CourseFull)]
        assert not unexpected
        assert len(succeeded) == 3
        assert len(rejected) == 5
        assert Enrollment.objects.filter(course=course).count() == 3


@needs_mysql
@pytest.mark.django_db(transaction=True)
def test_same_student_enrolling_twice_at_once_gets_a_clean_error(language, make_person):
    (student,) = make_students(make_person, 1)
    course = make_course(language, capacity=5)
    results = run_in_threads([lambda: enroll_student(course.pk, student.pk)] * 2)
    kinds = sorted(type(r[1]).__name__ if r[0] == "error" else "ok" for r in results)
    assert kinds == ["AlreadyEnrolled", "ok"]
    assert Enrollment.objects.filter(course=course).count() == 1


@needs_mysql
@pytest.mark.django_db(transaction=True)
def test_without_locking_the_course_is_overbooked(language, make_person):
    """Documents the bug the lock prevents: two seats checked, three people seated."""
    first, second, third = make_students(make_person, 3)
    course = make_course(language, capacity=2)
    enroll_student(course.pk, first.pk)  # one seat left

    both_checked = threading.Barrier(2, timeout=10)

    def naive(student):
        return lambda: _enroll(
            course.pk, student.pk, lock=False, between_check_and_insert=both_checked.wait
        )

    results = run_in_threads([naive(second), naive(third)])
    assert all(r[0] == "ok" for r in results)  # both saw a free seat
    assert Enrollment.objects.filter(course=course).count() == 3  # capacity is 2
