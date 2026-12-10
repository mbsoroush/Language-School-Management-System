"""Reports, each written twice: with the Django ORM and with plain SQL.

Both versions of a report return the same list of dictionaries (the tests prove it),
so the pairs read as a side-by-side comparison of ORM and SQL.

Two traps worth knowing, both handled below:

* **Join fan-out.** Joining a student to both enrollments and attendance multiplies
  rows (3 enrollments x 30 attendance rows = 90). A plain COUNT would be wrong, so the
  counts use COUNT(DISTINCT ...).
* **Windows and filters.** A window function is computed after WHERE, so "top N per
  course" needs the ranking in a subquery. Django 4.2+ builds that for you when you
  filter on a window annotation.

The raw SQL uses the default Django table names and avoids MySQL-only or SQLite-only
syntax, so it runs on MySQL 8 (the target) and, in the quick tests, on SQLite.
"""

from django.db import connection
from django.db.models import Avg, Count, Exists, F, OuterRef, Q, Subquery, Window
from django.db.models.functions import Rank

from academics.models import PASS_GRADE, Course, Enrollment
from attendance.models import AttendanceStatus
from people.models import Student, Teacher


def run_sql(sql, params=()):
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        columns = [column[0] for column in cursor.description]
        return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]


# --------------------------------------------------------------------------------------
# 1. Course summary: conditional aggregation
# --------------------------------------------------------------------------------------


def course_summary_orm():
    return list(
        Course.objects.annotate(
            enrolled=Count("enrollments"),
            graded=Count("enrollments__grade"),
            passed=Count("enrollments", filter=Q(enrollments__grade__gte=PASS_GRADE)),
            avg_grade=Avg("enrollments__grade"),
        )
        .order_by("pk")
        .values(
            "enrolled",
            "graded",
            "passed",
            "avg_grade",
            "semester",
            course_id=F("pk"),
            language_name=F("language__name"),
        )
    )


def course_summary_sql():
    return run_sql(
        """
        SELECT c.id AS course_id,
               l.name AS language_name,
               c.semester AS semester,
               COUNT(e.id) AS enrolled,
               COUNT(e.grade) AS graded,
               COUNT(CASE WHEN e.grade >= %s THEN 1 END) AS passed,
               AVG(e.grade) AS avg_grade
        FROM academics_course c
        JOIN academics_language l ON l.id = c.language_id
        LEFT JOIN academics_enrollment e ON e.course_id = c.id
        GROUP BY c.id, l.name, c.semester
        ORDER BY c.id
        """,
        [PASS_GRADE],
    )


# --------------------------------------------------------------------------------------
# 2. Grade ranking inside each course: window function
# --------------------------------------------------------------------------------------


def grade_ranking_orm(top=None):
    queryset = Enrollment.objects.filter(grade__isnull=False).annotate(
        place=Window(Rank(), partition_by=F("course_id"), order_by=F("grade").desc())
    )
    if top is not None:
        queryset = queryset.filter(place__lte=top)
    return list(
        queryset.order_by("course_id", "place", "student_id").values(
            "course_id", "student_id", "grade", "place"
        )
    )


def grade_ranking_sql(top=None):
    where = "WHERE place <= %s" if top is not None else ""
    return run_sql(
        f"""
        SELECT course_id, student_id, grade, place
        FROM (
            SELECT e.course_id AS course_id,
                   e.student_id AS student_id,
                   e.grade AS grade,
                   RANK() OVER (PARTITION BY e.course_id ORDER BY e.grade DESC) AS place
            FROM academics_enrollment e
            WHERE e.grade IS NOT NULL
        ) ranked
        {where}
        ORDER BY course_id, place, student_id
        """,
        [top] if top is not None else [],
    )


# --------------------------------------------------------------------------------------
# 3. Student overview: join fan-out, correlated Subquery and Exists
# --------------------------------------------------------------------------------------


def student_overview_orm():
    latest_grade = (
        Enrollment.objects.filter(student=OuterRef("pk"), grade__isnull=False)
        .order_by("-course__end_date", "-pk")
        .values("grade")[:1]
    )
    failed = Enrollment.objects.filter(student=OuterRef("pk"), grade__lt=PASS_GRADE)
    return list(
        Student.objects.annotate(
            enrollment_count=Count("enrollments", distinct=True),
            session_count=Count("attendances", distinct=True),
            present_count=Count(
                "attendances",
                filter=Q(attendances__status=AttendanceStatus.PRESENT),
                distinct=True,
            ),
            latest_grade=Subquery(latest_grade),
            has_failed=Exists(failed),
        )
        .order_by("pk")
        .values(
            "enrollment_count",
            "session_count",
            "present_count",
            "latest_grade",
            "has_failed",
            student_id=F("pk"),
        )
    )


def student_overview_sql():
    return run_sql(
        """
        SELECT s.id AS student_id,
               COUNT(DISTINCT e.id) AS enrollment_count,
               COUNT(DISTINCT a.id) AS session_count,
               COUNT(DISTINCT CASE WHEN a.status = 'present' THEN a.id END) AS present_count,
               (SELECT e2.grade
                FROM academics_enrollment e2
                JOIN academics_course c2 ON c2.id = e2.course_id
                WHERE e2.student_id = s.id AND e2.grade IS NOT NULL
                ORDER BY c2.end_date DESC, e2.id DESC
                LIMIT 1) AS latest_grade,
               EXISTS (SELECT 1
                       FROM academics_enrollment e3
                       WHERE e3.student_id = s.id AND e3.grade < %s) AS has_failed
        FROM people_student s
        LEFT JOIN academics_enrollment e ON e.student_id = s.id
        LEFT JOIN attendance_studentattendance a ON a.student_id = s.id
        GROUP BY s.id
        ORDER BY s.id
        """,
        [PASS_GRADE],
    )


# --------------------------------------------------------------------------------------
# 4. Teacher workload: several one-to-many joins at once
# --------------------------------------------------------------------------------------


def teacher_workload_orm():
    return list(
        Teacher.objects.annotate(
            course_count=Count("courses", distinct=True),
            student_count=Count("courses__enrollments__student", distinct=True),
            session_count=Count("sessions", distinct=True),
            absent_count=Count(
                "sessions",
                filter=Q(sessions__teacher_status=AttendanceStatus.ABSENT),
                distinct=True,
            ),
        )
        .order_by("pk")
        .values(
            "course_count",
            "student_count",
            "session_count",
            "absent_count",
            teacher_id=F("pk"),
        )
    )


def teacher_workload_sql():
    return run_sql(
        """
        SELECT t.id AS teacher_id,
               COUNT(DISTINCT c.id) AS course_count,
               COUNT(DISTINCT e.student_id) AS student_count,
               COUNT(DISTINCT s.id) AS session_count,
               COUNT(DISTINCT CASE WHEN s.teacher_status = 'absent' THEN s.id END) AS absent_count
        FROM people_teacher t
        LEFT JOIN academics_course c ON c.teacher_id = t.id
        LEFT JOIN academics_enrollment e ON e.course_id = c.id
        LEFT JOIN attendance_classsession s ON s.teacher_id = t.id
        GROUP BY t.id
        ORDER BY t.id
        """
    )


# Each report name maps to its (ORM version, SQL version).
REPORTS = {
    "course_summary": (course_summary_orm, course_summary_sql),
    "grade_ranking": (grade_ranking_orm, grade_ranking_sql),
    "student_overview": (student_overview_orm, student_overview_sql),
    "teacher_workload": (teacher_workload_orm, teacher_workload_sql),
}
