from django.db import models


class AttendanceStatus(models.TextChoices):
    PRESENT = "present", "Present"
    ABSENT = "absent", "Absent"


class ClassSession(models.Model):
    course = models.ForeignKey(
        "academics.Course", on_delete=models.PROTECT, related_name="sessions"
    )
    date = models.DateField()
    teacher = models.ForeignKey(
        "people.Teacher", on_delete=models.SET_NULL, null=True, blank=True, related_name="sessions"
    )
    teacher_status = models.CharField(
        max_length=7, choices=AttendanceStatus, default=AttendanceStatus.PRESENT
    )

    class Meta:
        ordering = ["-date"]
        indexes = [models.Index(fields=["date"], name="session_date_idx")]
        constraints = [
            models.UniqueConstraint(fields=["course", "date"], name="unique_course_session_date"),
        ]

    def __str__(self):
        return f"{self.course} on {self.date}"


class StudentAttendance(models.Model):
    session = models.ForeignKey(ClassSession, on_delete=models.CASCADE, related_name="attendances")
    student = models.ForeignKey(
        "people.Student", on_delete=models.PROTECT, related_name="attendances"
    )
    status = models.CharField(max_length=7, choices=AttendanceStatus)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["session", "student"], name="unique_session_student"),
        ]

    def __str__(self):
        return f"{self.student}: {self.status} ({self.session.date})"
