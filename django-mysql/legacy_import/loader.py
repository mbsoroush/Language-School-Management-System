"""Load data from the legacy course-project database into the new schema.

The work is split in two so it can be tested without the legacy database:

* ``extract_legacy`` reads the legacy tables into plain dictionaries.
* ``load_legacy`` validates those rows and writes them with the Django ORM.

Rules (see docs/schema-decisions.md): rows with unresolvable references are
skipped and reported, never repaired with invented data; short national IDs are
zero-padded; free-text languages are normalised; running the import twice gives
the same result.
"""

import datetime
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from academics.models import (
    MAX_GRADE,
    Course,
    CourseSchedule,
    Enrollment,
    Language,
    TeacherLanguage,
)
from attendance.models import AttendanceStatus, ClassSession, StudentAttendance
from people.models import Person, Staff, Student, Teacher

LEGACY_TABLES = [
    "persons",
    "student",
    "teacher",
    "responsible",
    "teacher_languages",
    "class",
    "class_days",
    "class_student",
    "roll_call_student",
    "roll_call_teacher",
]

SEX = {"man": Person.Sex.MALE, "woman": Person.Sex.FEMALE}
WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}
ATTENDANCE = {"present": AttendanceStatus.PRESENT, "absent": AttendanceStatus.ABSENT}
LANGUAGE_FIXES = {"persion": "Persian"}


@dataclass
class Report:
    imported: Counter = field(default_factory=Counter)
    skipped: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    def ok(self, entity):
        self.imported[entity] += 1

    def skip(self, entity, key, reason):
        self.skipped.append((entity, key, reason))

    def warn(self, entity, key, message):
        self.warnings.append((entity, key, message))

    def skipped_counts(self):
        return Counter(entity for entity, _, _ in self.skipped)

    def summary(self):
        lines = ["Imported:"]
        lines += [f"  {entity}: {n}" for entity, n in sorted(self.imported.items())]
        lines.append(f"Skipped: {len(self.skipped)}")
        lines += [f"  {entity} {key}: {reason}" for entity, key, reason in self.skipped]
        lines.append(f"Warnings: {len(self.warnings)}")
        lines += [f"  {entity} {key}: {message}" for entity, key, message in self.warnings]
        return "\n".join(lines)


def extract_legacy(connection):
    """Read every legacy table into a list of dictionaries."""
    data = {}
    with connection.cursor() as cursor:
        for table in LEGACY_TABLES:
            cursor.execute(f"SELECT * FROM `{table}`")
            columns = [column[0] for column in cursor.description]
            data[table] = [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]
    return data


def normalize_language(name):
    cleaned = " ".join(str(name).split())
    return LANGUAGE_FIXES.get(cleaned.lower(), cleaned.title())


def pad_national_id(value):
    text = str(value).strip()
    if not text.isdigit() or len(text) > 10:
        return None
    return text.zfill(10)


def to_date(value):
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    return datetime.date.fromisoformat(str(value))


def to_time(value):
    if isinstance(value, datetime.timedelta):  # MySQL TIME columns arrive as timedelta
        return (datetime.datetime.min + value).time()
    if isinstance(value, datetime.time):
        return value
    return datetime.time.fromisoformat(str(value))


def load_legacy(data, report=None):
    """Write legacy rows into the new schema. Call inside a transaction."""
    report = report or Report()
    people_ids = _load_people(data, report)
    students = _load_students(data, report, people_ids)
    teachers = _load_teachers(data, report, people_ids)
    _load_staff(data, report, people_ids)
    _load_teacher_languages(data, report, teachers)
    courses = _load_courses(data, report, teachers)
    _load_schedule(data, report, courses)
    _load_enrollments(data, report, courses, students)
    _load_attendance(data, report, courses, students, teachers)
    return report


def _load_people(data, report):
    loaded = set()
    for row in data.get("persons", []):
        key = row["ID"]
        national_id = pad_national_id(row["National_ID"])
        if national_id is None:
            report.skip("person", key, "national ID is not a number of at most 10 digits")
            continue
        sex = SEX.get(str(row["Sex"]).strip().lower())
        if sex is None:
            report.skip("person", key, f"unknown sex value {row['Sex']!r}")
            continue
        if Person.objects.filter(national_id=national_id).exclude(pk=key).exists():
            report.skip("person", key, "national ID already used by another person")
            continue
        if len(str(row["National_ID"]).strip()) < 10:
            report.warn("person", key, "national ID padded with leading zeros")
        Person.objects.update_or_create(
            pk=key,
            defaults={
                "first_name": str(row["FName"]).strip(),
                "last_name": str(row["LName"]).strip(),
                "national_id": national_id,
                "sex": sex,
                "phone_number": str(row["Phone_Number"]).strip(),
                "address": str(row["Address"] or "").strip(),
            },
        )
        loaded.add(key)
        report.ok("person")
    return loaded


def _load_students(data, report, people_ids):
    students = {}  # legacy student.Student_ID -> Student
    for row in data.get("student", []):
        person_id = row["Student_ID"]
        if person_id not in people_ids:
            report.skip("student", person_id, f"no person with id {person_id}")
            continue
        student, _ = Student.objects.update_or_create(
            person_id=person_id, defaults={"start_date": to_date(row["Start_Date"])}
        )
        students[person_id] = student
        report.ok("student")
    return students


def _load_teachers(data, report, people_ids):
    teachers = {}  # legacy teacher.ID -> Teacher
    for row in data.get("teacher", []):
        person_id = row["ID"]
        if person_id not in people_ids:
            report.skip("teacher", person_id, f"no person with id {person_id}")
            continue
        start = to_date(row["Startwork_Date"])
        end = to_date(row["Finishwork_Date"]) if row["Finishwork_Date"] else None
        if end is not None and end < start:
            report.warn("teacher", person_id, "finish date before start date; left empty")
            end = None
        teacher, _ = Teacher.objects.update_or_create(
            person_id=person_id, defaults={"start_date": start, "end_date": end}
        )
        teachers[person_id] = teacher
        report.ok("teacher")
    return teachers


def _load_staff(data, report, people_ids):
    for row in data.get("responsible", []):
        person_id = row["Responsible_ID"]
        if person_id not in people_ids:
            report.skip("staff", person_id, f"no person with id {person_id}")
            continue
        Staff.objects.update_or_create(
            person_id=person_id,
            defaults={
                "responsibility": str(row["Responsibility"]).strip(),
                "weekly_hours": row["Works_hours"],
            },
        )
        report.ok("staff")


def _load_teacher_languages(data, report, teachers):
    for row in data.get("teacher_languages", []):
        key = row["ID"]
        teacher = teachers.get(row["Teacher_ID"])
        if teacher is None:
            report.skip("teacher_language", key, f"teacher {row['Teacher_ID']} was not imported")
            continue
        language, _ = Language.objects.get_or_create(name=normalize_language(row["Languages"]))
        TeacherLanguage.objects.update_or_create(
            teacher=teacher,
            language=language,
            defaults={"certificate": str(row["Certificate"] or "").strip()},
        )
        report.ok("teacher_language")


def _load_courses(data, report, teachers):
    courses = {}  # legacy class.Class_ID -> Course
    for row in data.get("class", []):
        key = row["Class_ID"]
        start, end = to_date(row["Start_Date"]), to_date(row["Finish_Date"])
        if end < start:
            report.skip("course", key, "finish date before start date")
            continue
        if row["Number_sessions"] < 1 or row["Term"] < 1:
            report.skip("course", key, "number of sessions and semester must be positive")
            continue
        teacher = teachers.get(row["Teacher"])
        if row["Teacher"] is not None and teacher is None:
            report.warn("course", key, f"teacher {row['Teacher']} was not imported; no teacher set")
        language, _ = Language.objects.get_or_create(name=normalize_language(row["Language"]))
        course, _ = Course.objects.update_or_create(
            pk=key,
            defaults={
                "language": language,
                "teacher": teacher,
                "semester": row["Term"],
                "start_date": start,
                "end_date": end,
                "number_of_sessions": row["Number_sessions"],
            },
        )
        courses[key] = course
        report.ok("course")
    return courses


def _load_schedule(data, report, courses):
    for row in data.get("class_days", []):
        key = row["ID"]
        course = courses.get(row["Class_ID"])
        if course is None:
            report.skip("schedule", key, f"course {row['Class_ID']} was not imported")
            continue
        weekday = WEEKDAYS.get(str(row["Days"]).strip().lower())
        if weekday is None:
            report.skip("schedule", key, f"unknown weekday {row['Days']!r}")
            continue
        CourseSchedule.objects.get_or_create(
            course=course, weekday=weekday, start_time=to_time(row["Time"])
        )
        report.ok("schedule")


def _load_enrollments(data, report, courses, students):
    for row in data.get("class_student", []):
        key = row["ID"]
        course = courses.get(row["Class_ID"])
        student = students.get(row["Student_ID"])
        if course is None:
            report.skip("enrollment", key, f"course {row['Class_ID']} was not imported")
            continue
        if student is None:
            report.skip("enrollment", key, f"student {row['Student_ID']} was not imported")
            continue
        grade = None
        if row["Grade"] is not None:
            try:
                grade = Decimal(str(row["Grade"]))
            except InvalidOperation:
                grade = Decimal(-1)
            if not Decimal(0) <= grade <= MAX_GRADE:
                report.skip("enrollment", key, f"grade {row['Grade']!r} is outside 0 to 20")
                continue
        Enrollment.objects.update_or_create(
            course=course, student=student, defaults={"grade": grade}
        )
        report.ok("enrollment")


def _load_attendance(data, report, courses, students, teachers):
    # Sessions come from the teacher roll call first, because it knows the teacher.
    for row in data.get("roll_call_teacher", []):
        key = row["ID"]
        course = courses.get(row["Class_ID"])
        status = ATTENDANCE.get(str(row["Attendance"]).strip().lower())
        if course is None:
            report.skip("session", key, f"course {row['Class_ID']} was not imported")
            continue
        if status is None:
            report.skip("session", key, f"unknown attendance value {row['Attendance']!r}")
            continue
        teacher = teachers.get(row["Teacher_ID"])
        if teacher is None:
            report.warn(
                "session", key, f"teacher {row['Teacher_ID']} was not imported; no teacher set"
            )
        ClassSession.objects.update_or_create(
            course=course,
            date=to_date(row["Date"]),
            defaults={"teacher": teacher, "teacher_status": status},
        )
        report.ok("session")

    for row in data.get("roll_call_student", []):
        key = row["ID"]
        course = courses.get(row["Class_ID"])
        student = students.get(row["Student_ID"])
        status = ATTENDANCE.get(str(row["Attendance"]).strip().lower())
        if course is None:
            report.skip("attendance", key, f"course {row['Class_ID']} was not imported")
            continue
        if student is None:
            report.skip("attendance", key, f"student {row['Student_ID']} was not imported")
            continue
        if status is None:
            report.skip("attendance", key, f"unknown attendance value {row['Attendance']!r}")
            continue
        session, created = ClassSession.objects.get_or_create(
            course=course, date=to_date(row["Date"])
        )
        if created:
            report.warn(
                "attendance", key, "session had no teacher roll call; teacher status defaulted"
            )
        StudentAttendance.objects.update_or_create(
            session=session, student=student, defaults={"status": status}
        )
        report.ok("attendance")
