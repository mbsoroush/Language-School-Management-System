import csv

from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db.models import Count
from django.forms.models import BaseInlineFormSet
from django.http import HttpResponse

from .models import PASS_GRADE, Course, CourseSchedule, Enrollment, Language


class CapacityFormSet(BaseInlineFormSet):
    """Stop the course page from seating more students than the course capacity.

    This is a convenience for staff. The race-proof guard is
    ``academics.services.enroll_student``, which locks the course row.
    """

    def clean(self):
        super().clean()
        if any(self.errors) or self.instance.pk is None:
            return
        seated = sum(
            1 for form in self.forms if form.cleaned_data and not form.cleaned_data.get("DELETE")
        )
        if seated > self.instance.capacity:
            raise ValidationError(
                f"This course has {self.instance.capacity} seats but {seated} students are listed."
            )


class EnrollmentForm(forms.ModelForm):
    class Meta:
        model = Enrollment
        fields = ["course", "student", "grade"]

    def clean(self):
        cleaned = super().clean()
        course = cleaned.get("course")
        if course and self.instance.pk is None:
            taken = Enrollment.objects.filter(course=course).count()
            if taken >= course.capacity:
                raise ValidationError(f"{course} is full ({course.capacity} seats).")
        return cleaned


class ScheduleInline(admin.TabularInline):
    model = CourseSchedule
    extra = 0


class CourseEnrollmentInline(admin.TabularInline):
    model = Enrollment
    formset = CapacityFormSet
    extra = 0
    fields = ["student", "grade"]
    autocomplete_fields = ["student"]


@admin.register(Language)
class LanguageAdmin(admin.ModelAdmin):
    search_fields = ["name"]


@admin.action(description="Export roster of selected courses to CSV")
def export_roster_csv(modeladmin, request, queryset):
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="rosters.csv"'
    writer = csv.writer(response)
    writer.writerow(["course_id", "language", "semester", "last_name", "first_name", "grade"])
    enrollments = (
        Enrollment.objects.filter(course__in=queryset)
        .select_related("course__language", "student__person")
        .order_by("course_id", "student__person__last_name")
    )
    for e in enrollments:
        person = e.student.person
        writer.writerow(
            [
                e.course_id,
                e.course.language.name,
                e.course.semester,
                person.last_name,
                person.first_name,
                "" if e.grade is None else e.grade,
            ]
        )
    return response


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = [
        "language",
        "semester",
        "teacher",
        "start_date",
        "end_date",
        "capacity",
        "enrolled",
        "seats_left",
    ]
    list_filter = ["language", "semester"]
    list_select_related = ["language", "teacher__person"]
    search_fields = ["language__name", "teacher__person__last_name"]
    date_hierarchy = "start_date"
    autocomplete_fields = ["language", "teacher"]
    inlines = [ScheduleInline, CourseEnrollmentInline]
    actions = [export_roster_csv]

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(enrolled_total=Count("enrollments"))

    @admin.display(description="Enrolled", ordering="enrolled_total")
    def enrolled(self, obj):
        return obj.enrolled_total

    @admin.display(description="Seats left")
    def seats_left(self, obj):
        return obj.capacity - obj.enrolled_total


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    form = EnrollmentForm
    list_display = ["student", "course", "grade", "passed"]
    list_filter = ["course__language", "course__semester"]
    list_select_related = ["student__person", "course__language"]
    search_fields = ["student__person__last_name", "course__language__name"]
    autocomplete_fields = ["course", "student"]

    @admin.display(boolean=True, description="Passed")
    def passed(self, obj):
        return None if obj.grade is None else obj.grade >= PASS_GRADE
