from decimal import Decimal

from django.db import models

PASS_GRADE = Decimal("10")
MAX_GRADE = Decimal("20")


class Language(models.Model):
    name = models.CharField(max_length=50, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class TeacherLanguage(models.Model):
    teacher = models.ForeignKey(
        "people.Teacher", on_delete=models.CASCADE, related_name="languages"
    )
    language = models.ForeignKey(Language, on_delete=models.PROTECT, related_name="teacher_links")
    certificate = models.CharField(max_length=50, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["teacher", "language"], name="unique_teacher_language"),
        ]

    def __str__(self):
        return f"{self.teacher} - {self.language}"


class Course(models.Model):
    language = models.ForeignKey(Language, on_delete=models.PROTECT, related_name="courses")
    teacher = models.ForeignKey(
        "people.Teacher", on_delete=models.SET_NULL, null=True, blank=True, related_name="courses"
    )
    semester = models.PositiveSmallIntegerField()
    start_date = models.DateField()
    end_date = models.DateField()
    number_of_sessions = models.PositiveSmallIntegerField()
    capacity = models.PositiveSmallIntegerField(default=15)

    class Meta:
        ordering = ["-start_date", "language"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_date__gte=models.F("start_date")),
                name="course_end_after_start",
            ),
            models.CheckConstraint(
                condition=models.Q(number_of_sessions__gt=0), name="course_sessions_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(capacity__gt=0), name="course_capacity_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(semester__gte=1), name="course_semester_positive"
            ),
        ]

    def __str__(self):
        return f"{self.language} semester {self.semester} ({self.start_date})"


class CourseSchedule(models.Model):
    class Weekday(models.IntegerChoices):  # matches date.weekday()
        MONDAY = 0
        TUESDAY = 1
        WEDNESDAY = 2
        THURSDAY = 3
        FRIDAY = 4
        SATURDAY = 5
        SUNDAY = 6

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="schedule")
    weekday = models.PositiveSmallIntegerField(choices=Weekday)
    start_time = models.TimeField()

    class Meta:
        ordering = ["course", "weekday", "start_time"]
        constraints = [
            models.UniqueConstraint(
                fields=["course", "weekday", "start_time"], name="unique_course_slot"
            ),
            models.CheckConstraint(
                condition=models.Q(weekday__lte=6), name="schedule_weekday_valid"
            ),
        ]

    def __str__(self):
        return f"{self.course} - {self.get_weekday_display()} {self.start_time:%H:%M}"


class Enrollment(models.Model):
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="enrollments")
    student = models.ForeignKey(
        "people.Student", on_delete=models.PROTECT, related_name="enrollments"
    )
    grade = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["course", "student"], name="unique_course_student"),
            models.CheckConstraint(
                condition=models.Q(grade__isnull=True)
                | (models.Q(grade__gte=0) & models.Q(grade__lte=20)),
                name="enrollment_grade_0_to_20",
            ),
        ]

    def __str__(self):
        return f"{self.student} in {self.course}"
