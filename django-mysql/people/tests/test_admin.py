import csv
import datetime
import io

import pytest
from django.contrib import admin
from django.forms import inlineformset_factory
from django.urls import reverse

from academics.admin import CapacityFormSet, CourseEnrollmentInline, EnrollmentForm
from academics.models import Course, Enrollment
from academics.seeding import seed_demo
from attendance.models import ClassSession, StudentAttendance
from people.models import Student, User

TODAY = datetime.date(2026, 6, 1)


@pytest.fixture
def staff_client(client, db):
    user = User.objects.create_superuser("admin-test", password="not-a-real-password")
    client.force_login(user)
    return client


@pytest.fixture
def demo(db):
    seed_demo(students=30, teachers=5, courses=8, seed=9, today=TODAY)


def registered_models():
    return sorted(
        (model for model in admin.site._registry if model._meta.app_label != "auth"),
        key=lambda model: model._meta.label,
    )


@pytest.mark.parametrize("model", registered_models(), ids=lambda m: m._meta.label)
def test_changelist_and_add_pages_load(staff_client, demo, model):
    name = f"{model._meta.app_label}_{model._meta.model_name}"
    assert staff_client.get(reverse(f"admin:{name}_changelist")).status_code == 200
    assert staff_client.get(reverse(f"admin:{name}_add")).status_code == 200


def test_every_course_page_loads(staff_client, demo):
    for course in Course.objects.all():
        url = reverse("admin:academics_course_change", args=[course.pk])
        assert staff_client.get(url).status_code == 200


def test_student_and_session_change_pages_load(staff_client, demo):
    student = Student.objects.first()
    session = ClassSession.objects.first()
    url = reverse("admin:people_student_change", args=[student.pk])
    assert staff_client.get(url).status_code == 200
    url = reverse("admin:attendance_classsession_change", args=[session.pk])
    assert staff_client.get(url).status_code == 200


def test_roster_csv_export(staff_client, demo):
    course = Course.objects.filter(enrollments__isnull=False).first()
    response = staff_client.post(
        reverse("admin:academics_course_changelist"),
        {"action": "export_roster_csv", "_selected_action": [course.pk]},
    )
    assert response["Content-Type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(response.content.decode())))
    assert rows[0][:3] == ["course_id", "language", "semester"]
    assert len(rows) - 1 == course.enrollments.count()


def test_mark_all_present_fills_only_missing_rows(staff_client, demo):
    session = ClassSession.objects.filter(course__enrollments__isnull=False).first()
    enrolled = session.course.enrollments.count()
    StudentAttendance.objects.filter(session=session).delete()
    first = session.course.enrollments.first().student
    StudentAttendance.objects.create(session=session, student=first, status="absent")

    staff_client.post(
        reverse("admin:attendance_classsession_changelist"),
        {"action": "mark_all_present", "_selected_action": [session.pk]},
    )
    assert session.attendances.count() == enrolled
    assert session.attendances.get(student=first).status == "absent"  # left untouched
    assert session.attendances.filter(status="present").count() == enrolled - 1


def test_enrollment_form_rejects_a_full_course(db, course, make_person):
    students = [Student.objects.create(person=make_person(), start_date=TODAY) for _ in range(3)]
    Enrollment.objects.create(course=course, student=students[0])  # capacity is 2
    Enrollment.objects.create(course=course, student=students[1])
    form = EnrollmentForm({"course": course.pk, "student": students[2].pk, "grade": ""})
    assert not form.is_valid()
    assert "full" in str(form.errors)


def test_course_page_formset_rejects_too_many_students(db, course, make_person):
    students = [Student.objects.create(person=make_person(), start_date=TODAY) for _ in range(3)]
    assert CourseEnrollmentInline.formset is CapacityFormSet
    formset_class = inlineformset_factory(
        Course, Enrollment, formset=CapacityFormSet, fields=["student", "grade"], extra=0
    )
    data = {
        "enrollments-TOTAL_FORMS": "3",
        "enrollments-INITIAL_FORMS": "0",
        "enrollments-MIN_NUM_FORMS": "0",
        "enrollments-MAX_NUM_FORMS": "1000",
    }
    for index, student in enumerate(students):
        data[f"enrollments-{index}-student"] = str(student.pk)
        data[f"enrollments-{index}-grade"] = ""
    formset = formset_class(data, instance=course)
    assert not formset.is_valid()
    assert "seats" in str(formset.non_form_errors())
