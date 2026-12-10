import datetime
from datetime import time
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from academics.models import Course, CourseSchedule, Enrollment, Language


def test_language_names_are_unique(language):
    with pytest.raises(IntegrityError), transaction.atomic():
        Language.objects.create(name="English")


@pytest.mark.parametrize(
    "overrides",
    [
        {"end_date": datetime.date(2024, 12, 31)},
        {"number_of_sessions": 0},
        {"capacity": 0},
        {"semester": 0},
    ],
)
def test_course_rejects_invalid_values(language, overrides):
    values = {
        "language": language,
        "semester": 1,
        "start_date": datetime.date(2025, 1, 1),
        "end_date": datetime.date(2025, 3, 1),
        "number_of_sessions": 12,
        "capacity": 10,
        **overrides,
    }
    with pytest.raises(IntegrityError), transaction.atomic():
        Course.objects.create(**values)


def test_schedule_slot_is_unique_per_course(course):
    CourseSchedule.objects.create(course=course, weekday=0, start_time=time(18, 0))
    with pytest.raises(IntegrityError), transaction.atomic():
        CourseSchedule.objects.create(course=course, weekday=0, start_time=time(18, 0))


def test_student_cannot_enroll_twice(course, student):
    Enrollment.objects.create(course=course, student=student)
    with pytest.raises(IntegrityError), transaction.atomic():
        Enrollment.objects.create(course=course, student=student)


@pytest.mark.parametrize("grade", [Decimal("-1"), Decimal("20.5"), Decimal("21")])
def test_grade_must_be_between_0_and_20(course, student, grade):
    with pytest.raises(IntegrityError), transaction.atomic():
        Enrollment.objects.create(course=course, student=student, grade=grade)


@pytest.mark.parametrize("grade", [None, Decimal("0"), Decimal("17.5"), Decimal("20")])
def test_valid_grades_are_accepted(course, student, grade):
    enrollment = Enrollment.objects.create(course=course, student=student, grade=grade)
    assert enrollment.pk is not None


def test_student_with_enrollments_cannot_be_deleted(course, student):
    Enrollment.objects.create(course=course, student=student)
    with pytest.raises(ProtectedError):
        student.delete()
