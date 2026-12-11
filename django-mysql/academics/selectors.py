"""Read-side queries, written twice to show the N+1 problem and its fix."""

from django.db.models import Prefetch

from academics.models import Course, Enrollment


def _roster_row(course, enrollments):
    teacher = course.teacher.person.last_name if course.teacher else None
    return {
        "course_id": course.pk,
        "language": course.language.name,
        "teacher": teacher,
        "students": [enrollment.student.person.last_name for enrollment in enrollments],
    }


def course_rosters_naive(limit=None):
    """One query for the courses, then several more for EVERY course and EVERY student.

    Every ``course.language``, ``course.teacher``, ``.person``, ``course.enrollments`` and
    ``enrollment.student`` below is a lazy lookup that runs its own SELECT: the classic
    N+1 problem. It works, and it is correct, but the query count grows with the data.
    """
    courses = Course.objects.order_by("pk")[:limit]
    return [_roster_row(course, course.enrollments.order_by("pk")) for course in courses]


def course_rosters(limit=None):
    """The same result in two queries, however many courses and students there are.

    ``select_related`` joins one-to-one and many-to-one relations into the main query;
    ``prefetch_related`` runs one extra query for a one-to-many relation and stitches
    the rows together in Python.
    """
    courses = (
        Course.objects.select_related("language", "teacher__person")
        .prefetch_related(
            Prefetch(
                "enrollments",
                queryset=Enrollment.objects.select_related("student__person").order_by("pk"),
            )
        )
        .order_by("pk")[:limit]
    )
    return [_roster_row(course, course.enrollments.all()) for course in courses]
