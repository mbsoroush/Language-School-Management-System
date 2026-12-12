from django.contrib import admin, messages
from django.db.models import Count, Q

from .models import AttendanceStatus, ClassSession, StudentAttendance


class StudentAttendanceInline(admin.TabularInline):
    model = StudentAttendance
    extra = 0
    fields = ["student", "status"]
    autocomplete_fields = ["student"]


@admin.action(description="Mark every enrolled student present (where not yet recorded)")
def mark_all_present(modeladmin, request, queryset):
    added = 0
    for session in queryset.select_related("course"):
        before = session.attendances.count()
        student_ids = session.course.enrollments.values_list("student_id", flat=True)
        StudentAttendance.objects.bulk_create(
            [
                StudentAttendance(
                    session=session, student_id=student_id, status=AttendanceStatus.PRESENT
                )
                for student_id in student_ids
            ],
            ignore_conflicts=True,  # students already recorded keep their status
        )
        added += session.attendances.count() - before
    modeladmin.message_user(request, f"Recorded {added} new attendance rows.", messages.SUCCESS)


@admin.register(ClassSession)
class ClassSessionAdmin(admin.ModelAdmin):
    list_display = ["course", "date", "teacher", "teacher_status", "present", "recorded"]
    list_filter = ["teacher_status", "course__language"]
    list_select_related = ["course__language", "teacher__person"]
    date_hierarchy = "date"
    search_fields = ["course__language__name", "teacher__person__last_name"]
    autocomplete_fields = ["teacher"]
    inlines = [StudentAttendanceInline]
    actions = [mark_all_present]

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .annotate(
                recorded_total=Count("attendances"),
                present_total=Count("attendances", filter=Q(attendances__status="present")),
            )
        )

    @admin.display(description="Present", ordering="present_total")
    def present(self, obj):
        return obj.present_total

    @admin.display(description="Recorded", ordering="recorded_total")
    def recorded(self, obj):
        return obj.recorded_total


@admin.register(StudentAttendance)
class StudentAttendanceAdmin(admin.ModelAdmin):
    list_display = ["student", "session", "status"]
    list_filter = ["status"]
    list_select_related = ["student__person", "session__course__language"]
    search_fields = ["student__person__last_name"]
    autocomplete_fields = ["student", "session"]
