import datetime

import pytest
from django.db import IntegrityError, transaction

from attendance.models import AttendanceStatus, ClassSession, StudentAttendance


def test_one_session_per_course_and_date(course):
    day = datetime.date(2025, 1, 6)
    ClassSession.objects.create(course=course, date=day)
    with pytest.raises(IntegrityError), transaction.atomic():
        ClassSession.objects.create(course=course, date=day)


def test_student_is_marked_once_per_session(course, student):
    session = ClassSession.objects.create(course=course, date=datetime.date(2025, 1, 6))
    StudentAttendance.objects.create(
        session=session, student=student, status=AttendanceStatus.PRESENT
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        StudentAttendance.objects.create(
            session=session, student=student, status=AttendanceStatus.ABSENT
        )
