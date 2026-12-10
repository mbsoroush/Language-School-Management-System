import datetime
from decimal import Decimal

import pytest

from academics.models import Course, Enrollment
from academics.seeding import seed_demo
from attendance.models import AttendanceStatus, ClassSession, StudentAttendance
from people.models import Student
from reports.queries import (
    REPORTS,
    course_summary_orm,
    course_summary_sql,
    grade_ranking_orm,
    grade_ranking_sql,
    student_overview_orm,
    student_overview_sql,
)

TODAY = datetime.date(2026, 6, 1)


def normalise(rows):
    """Make ORM and SQL rows comparable (Decimal vs float, bool vs 0/1)."""

    def clean(value):
        if isinstance(value, bool):
            return int(value)
        if isinstance(value, Decimal | float):
            return round(float(value), 6)
        return value

    return [{key: clean(value) for key, value in row.items()} for row in rows]


@pytest.fixture
def demo(db):
    seed_demo(students=40, teachers=6, courses=15, seed=11, today=TODAY)


@pytest.mark.parametrize("name", sorted(REPORTS))
def test_orm_and_sql_return_identical_rows(demo, name):
    orm_version, sql_version = REPORTS[name]
    orm_rows, sql_rows = normalise(orm_version()), normalise(sql_version())
    assert orm_rows, "the report should not be empty on the demo data"
    assert orm_rows == sql_rows


@pytest.mark.parametrize("top", [1, 3])
def test_top_n_ranking_matches_in_orm_and_sql(demo, top):
    assert normalise(grade_ranking_orm(top)) == normalise(grade_ranking_sql(top))


# ---- small hand-checked scenarios ------------------------------------------------------


@pytest.fixture
def small(course, make_person):
    """One course (capacity 2 in conftest, raised here) with three graded students."""
    Course.objects.filter(pk=course.pk).update(capacity=10)
    students = [
        Student.objects.create(person=make_person(), start_date=datetime.date(2024, 1, 1))
        for _ in range(4)
    ]
    for student, grade in zip(
        students, [Decimal("18"), Decimal("12"), Decimal("8"), None], strict=True
    ):
        Enrollment.objects.create(course=course, student=student, grade=grade)
    return course, students


def test_course_summary_numbers(small):
    course, _ = small
    row = next(r for r in course_summary_orm() if r["course_id"] == course.pk)
    assert (row["enrolled"], row["graded"], row["passed"]) == (4, 3, 2)
    assert round(float(row["avg_grade"]), 4) == round((18 + 12 + 8) / 3, 4)
    sql_row = next(r for r in course_summary_sql() if r["course_id"] == course.pk)
    assert normalise([row]) == normalise([sql_row])


def test_ties_share_a_rank_and_leave_a_gap(course, make_person):
    students = [
        Student.objects.create(person=make_person(), start_date=datetime.date(2024, 1, 1))
        for _ in range(3)
    ]
    Course.objects.filter(pk=course.pk).update(capacity=10)
    for student, grade in zip(students, [Decimal("19"), Decimal("19"), Decimal("15")], strict=True):
        Enrollment.objects.create(course=course, student=student, grade=grade)
    places = [row["place"] for row in grade_ranking_orm()]
    assert places == [1, 1, 3]
    assert [row["place"] for row in grade_ranking_sql()] == [1, 1, 3]


def test_counts_are_not_inflated_by_join_fan_out(course, make_person, language):
    """2 enrollments x 3 attendance rows would give 6 with a naive COUNT."""
    student = Student.objects.create(person=make_person(), start_date=datetime.date(2024, 1, 1))
    Course.objects.filter(pk=course.pk).update(capacity=10)
    other = Course.objects.create(
        language=language,
        semester=2,
        start_date=datetime.date(2025, 4, 1),
        end_date=datetime.date(2025, 5, 1),
        number_of_sessions=10,
    )
    for c in (course, other):
        Enrollment.objects.create(course=c, student=student, grade=Decimal("14"))
    for day in range(3):
        session = ClassSession.objects.create(
            course=course, date=datetime.date(2025, 1, 6) + datetime.timedelta(days=day)
        )
        StudentAttendance.objects.create(
            session=session,
            student=student,
            status=AttendanceStatus.PRESENT if day < 2 else AttendanceStatus.ABSENT,
        )
    for rows in (student_overview_orm(), student_overview_sql()):
        row = next(r for r in rows if r["student_id"] == student.pk)
        assert (row["enrollment_count"], row["session_count"], row["present_count"]) == (2, 3, 2)


def test_latest_grade_and_failure_flag(course, make_person, language):
    student = Student.objects.create(person=make_person(), start_date=datetime.date(2024, 1, 1))
    older = Course.objects.create(
        language=language,
        semester=1,
        start_date=datetime.date(2024, 1, 1),
        end_date=datetime.date(2024, 2, 1),
        number_of_sessions=10,
    )
    Enrollment.objects.create(course=older, student=student, grade=Decimal("7"))
    Enrollment.objects.create(course=course, student=student, grade=Decimal("16"))
    for rows in (student_overview_orm(), student_overview_sql()):
        row = next(r for r in rows if r["student_id"] == student.pk)
        assert float(row["latest_grade"]) == 16.0  # the newer course
        assert bool(row["has_failed"]) is True  # but a 7 exists in the older one
