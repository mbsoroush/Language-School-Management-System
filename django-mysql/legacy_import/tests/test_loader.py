import datetime
from datetime import date, timedelta

import pytest

from academics.models import Course, CourseSchedule, Enrollment, Language, TeacherLanguage
from attendance.models import ClassSession, StudentAttendance
from legacy_import.loader import (
    load_legacy,
    normalize_language,
    pad_national_id,
    to_time,
)
from people.models import Person, Staff, Student, Teacher


def person(pk, national_id, sex="man"):
    return {
        "ID": pk,
        "FName": f"First{pk}",
        "LName": f"Last{pk}",
        "National_ID": national_id,
        "Sex": sex,
        "Phone_Number": "09120000000",
        "Address": "Somewhere",
    }


@pytest.fixture
def legacy():
    """A small legacy dataset that includes the kinds of defects found in the real dump."""
    d = date
    return {
        "persons": [
            person(1, 123456789),  # 9 digits: leading zero lost
            person(2, 1234567890, "woman"),
            person(3, 2345678901, "woman"),  # teacher
            person(4, 3456789012),  # teacher
            person(5, 4567890123, "woman"),  # staff
            person(6, 12345678901234),  # too long: skipped
        ],
        "student": [
            {"ID": 1, "Student_ID": 1, "Start_Date": d(2021, 1, 1)},
            {"ID": 2, "Student_ID": 2, "Start_Date": d(2022, 1, 1)},
            {"ID": 3, "Student_ID": 99, "Start_Date": d(2022, 1, 1)},  # orphan
        ],
        "teacher": [
            {"ID": 3, "Startwork_Date": d(2020, 1, 1), "Finishwork_Date": d(2030, 1, 1)},
            {"ID": 4, "Startwork_Date": d(2020, 1, 1), "Finishwork_Date": d(2019, 1, 1)},
            {"ID": 210, "Startwork_Date": d(2020, 1, 1), "Finishwork_Date": d(2030, 1, 1)},
        ],
        "responsible": [{"Responsible_ID": 5, "Responsibility": "Reception", "Works_hours": 20}],
        "teacher_languages": [
            {"ID": 1, "Teacher_ID": 3, "Languages": "Persion", "Certificate": "IELTS"},
            {"ID": 2, "Teacher_ID": 210, "Languages": "English", "Certificate": ""},
        ],
        "class": [
            {
                "Class_ID": 1,
                "Language": "Persion",
                "Teacher": 3,
                "Start_Date": d(2024, 1, 1),
                "Finish_Date": d(2024, 3, 1),
                "Number_sessions": 12,
                "Term": 1,
            },
            {
                "Class_ID": 2,
                "Language": "english",
                "Teacher": 210,
                "Start_Date": d(2024, 1, 1),
                "Finish_Date": d(2024, 3, 1),
                "Number_sessions": 12,
                "Term": 2,
            },
            {
                "Class_ID": 3,
                "Language": "English",
                "Teacher": 4,
                "Start_Date": d(2024, 5, 1),
                "Finish_Date": d(2024, 1, 1),
                "Number_sessions": 12,
                "Term": 1,
            },
        ],
        "class_days": [
            {"ID": 1, "Class_ID": 1, "Days": "Saturday", "Time": timedelta(hours=18)},
            {"ID": 2, "Class_ID": 1, "Days": "Funday", "Time": timedelta(hours=18)},
            {"ID": 3, "Class_ID": 3, "Days": "Monday", "Time": timedelta(hours=9)},
        ],
        "class_student": [
            {"ID": 1, "Class_ID": 1, "Student_ID": 1, "Grade": 15},
            {"ID": 2, "Class_ID": 1, "Student_ID": 2, "Grade": None},
            {"ID": 3, "Class_ID": 1, "Student_ID": 99, "Grade": 12},  # orphan student
            {"ID": 4, "Class_ID": 2, "Student_ID": 1, "Grade": 25},  # impossible grade
        ],
        "roll_call_teacher": [
            {
                "ID": 1,
                "Class_ID": 1,
                "Teacher_ID": 3,
                "Date": d(2024, 1, 6),
                "Attendance": "Absent",
            },
        ],
        "roll_call_student": [
            {
                "ID": 1,
                "Class_ID": 1,
                "Student_ID": 1,
                "Date": d(2024, 1, 6),
                "Attendance": "Present",
            },
            {
                "ID": 2,
                "Class_ID": 1,
                "Student_ID": 2,
                "Date": d(2024, 1, 6),
                "Attendance": "Absent",
            },
            {
                "ID": 3,
                "Class_ID": 1,
                "Student_ID": 1,
                "Date": d(2024, 1, 13),
                "Attendance": "Present",
            },
            {
                "ID": 4,
                "Class_ID": 1,
                "Student_ID": 99,
                "Date": d(2024, 1, 6),
                "Attendance": "Present",
            },
        ],
    }


def counts():
    return {
        "people": Person.objects.count(),
        "students": Student.objects.count(),
        "teachers": Teacher.objects.count(),
        "staff": Staff.objects.count(),
        "languages": Language.objects.count(),
        "teacher_languages": TeacherLanguage.objects.count(),
        "courses": Course.objects.count(),
        "schedule": CourseSchedule.objects.count(),
        "enrollments": Enrollment.objects.count(),
        "sessions": ClassSession.objects.count(),
        "attendance": StudentAttendance.objects.count(),
    }


def test_expected_rows_are_imported(db, legacy):
    load_legacy(legacy)
    assert counts() == {
        "people": 5,
        "students": 2,
        "teachers": 2,
        "staff": 1,
        "languages": 2,
        "teacher_languages": 1,
        "courses": 2,
        "schedule": 1,
        "enrollments": 2,
        "sessions": 2,
        "attendance": 3,
    }


def test_orphans_and_invalid_rows_are_skipped_and_reported(db, legacy):
    report = load_legacy(legacy)
    assert dict(report.skipped_counts()) == {
        "person": 1,
        "student": 1,
        "teacher": 1,
        "teacher_language": 1,
        "course": 1,
        "schedule": 2,
        "enrollment": 2,
        "attendance": 1,
    }


def test_national_ids_are_padded_to_ten_digits(db, legacy):
    load_legacy(legacy)
    assert Person.objects.get(pk=1).national_id == "0123456789"
    assert not Person.objects.exclude(national_id__regex=r"^[0-9]{10}$").exists()


def test_languages_are_normalised(db, legacy):
    load_legacy(legacy)
    assert set(Language.objects.values_list("name", flat=True)) == {"Persian", "English"}


def test_course_keeps_legacy_id_and_loses_missing_teacher(db, legacy):
    report = load_legacy(legacy)
    assert Course.objects.get(pk=1).teacher.person_id == 3
    assert Course.objects.get(pk=2).teacher is None
    assert any(entity == "course" and key == 2 for entity, key, _ in report.warnings)


def test_invalid_teacher_end_date_is_dropped_with_a_warning(db, legacy):
    report = load_legacy(legacy)
    assert Teacher.objects.get(person_id=4).end_date is None
    assert any(entity == "teacher" and key == 4 for entity, key, _ in report.warnings)


def test_teacher_attendance_and_sessions(db, legacy):
    load_legacy(legacy)
    first = ClassSession.objects.get(course_id=1, date=datetime.date(2024, 1, 6))
    assert first.teacher.person_id == 3
    assert first.teacher_status == "absent"
    assert ClassSession.objects.get(course_id=1, date=datetime.date(2024, 1, 13)).teacher is None


def test_schedule_time_is_converted_from_mysql_timedelta(db, legacy):
    load_legacy(legacy)
    slot = CourseSchedule.objects.get()
    assert slot.weekday == 5
    assert slot.start_time == datetime.time(18, 0)


def test_import_is_idempotent(db, legacy):
    load_legacy(legacy)
    first = counts()
    load_legacy(legacy)
    assert counts() == first


def test_rerun_does_not_override_changed_capacity(db, legacy):
    load_legacy(legacy)
    Course.objects.filter(pk=1).update(capacity=30)
    load_legacy(legacy)
    assert Course.objects.get(pk=1).capacity == 30


@pytest.mark.parametrize(
    ("value", "expected"),
    [(123, "0000000123"), ("0123456789", "0123456789"), (12345678901, None), ("12ab", None)],
)
def test_pad_national_id(value, expected):
    assert pad_national_id(value) == expected


def test_helpers():
    assert normalize_language("  persion ") == "Persian"
    assert normalize_language("ENGLISH") == "English"
    assert to_time(timedelta(hours=9, minutes=30)) == datetime.time(9, 30)
