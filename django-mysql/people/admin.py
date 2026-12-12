from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.db.models import Count

from academics.models import Enrollment, TeacherLanguage

from .models import Person, Staff, Student, Teacher, User

admin.site.register(User, UserAdmin)


class StudentEnrollmentInline(admin.TabularInline):
    model = Enrollment
    extra = 0
    fields = ["course", "grade"]
    autocomplete_fields = ["course"]


class TeacherLanguageInline(admin.TabularInline):
    model = TeacherLanguage
    extra = 0
    fields = ["language", "certificate"]


@admin.register(Person)
class PersonAdmin(admin.ModelAdmin):
    list_display = ["last_name", "first_name", "national_id", "sex", "phone_number", "roles"]
    list_filter = ["sex"]
    search_fields = ["last_name", "first_name", "national_id", "phone_number"]

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("student", "teacher", "staff")

    @admin.display(description="Roles")
    def roles(self, obj):
        return ", ".join(role for role in ("student", "teacher", "staff") if hasattr(obj, role))


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ["person", "start_date", "enrollment_count"]
    list_select_related = ["person"]
    search_fields = ["person__last_name", "person__first_name", "person__national_id"]
    autocomplete_fields = ["person"]
    date_hierarchy = "start_date"
    inlines = [StudentEnrollmentInline]

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(enrollments_total=Count("enrollments"))

    @admin.display(description="Enrollments", ordering="enrollments_total")
    def enrollment_count(self, obj):
        return obj.enrollments_total


@admin.register(Teacher)
class TeacherAdmin(admin.ModelAdmin):
    list_display = ["person", "start_date", "end_date", "course_count"]
    list_select_related = ["person"]
    search_fields = ["person__last_name", "person__first_name"]
    autocomplete_fields = ["person"]
    inlines = [TeacherLanguageInline]

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(courses_total=Count("courses"))

    @admin.display(description="Courses", ordering="courses_total")
    def course_count(self, obj):
        return obj.courses_total


@admin.register(Staff)
class StaffAdmin(admin.ModelAdmin):
    list_display = ["person", "responsibility", "weekly_hours"]
    list_select_related = ["person"]
    search_fields = ["person__last_name", "responsibility"]
    autocomplete_fields = ["person"]
