"""Business operations that must be safe under concurrent use."""

from django.db import transaction

from academics.models import Course, Enrollment


class EnrollmentError(Exception):
    """Base class for enrollment problems the caller can report to the user."""


class AlreadyEnrolled(EnrollmentError):
    pass


class CourseFull(EnrollmentError):
    pass


def enroll_student(course_id, student_id):
    """Enroll a student, never exceeding the course capacity, even under concurrency.

    A CHECK constraint cannot count rows, so capacity is protected with a lock:
    ``SELECT ... FOR UPDATE`` on the course row makes concurrent enrollments for the
    same course take turns, while enrollments for other courses are not blocked.

    The lock must be the first query of the transaction. MySQL's default isolation
    level (REPEATABLE READ) fixes the snapshot used by plain SELECTs at the first plain
    SELECT; locking first guarantees the count below already sees the enrollments
    committed by whoever held the lock before us.
    """
    return _enroll(course_id, student_id, lock=True)


def _enroll(course_id, student_id, *, lock, between_check_and_insert=None):
    """Implementation shared with the tests.

    ``lock=False`` is the naive version, kept only so a test can show the race it
    suffers from. ``between_check_and_insert`` lets a test pause both threads after
    the capacity check, which makes the race deterministic.
    """
    with transaction.atomic():
        courses = Course.objects.select_for_update() if lock else Course.objects
        course = courses.get(pk=course_id)
        if Enrollment.objects.filter(course=course, student_id=student_id).exists():
            raise AlreadyEnrolled(f"student {student_id} is already in course {course_id}")
        if Enrollment.objects.filter(course=course).count() >= course.capacity:
            raise CourseFull(f"course {course_id} has no free seats")
        if between_check_and_insert is not None:
            between_check_and_insert()
        return Enrollment.objects.create(course=course, student_id=student_id)
