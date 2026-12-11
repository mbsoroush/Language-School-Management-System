from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models


class User(AbstractUser):
    pass


class Person(models.Model):
    class Sex(models.TextChoices):
        MALE = "M", "Male"
        FEMALE = "F", "Female"

    first_name = models.CharField(max_length=50)
    last_name = models.CharField(max_length=50)
    national_id = models.CharField(
        max_length=10,
        unique=True,
        validators=[RegexValidator(r"^\d{10}$", "National ID must be exactly 10 digits.")],
    )
    sex = models.CharField(max_length=1, choices=Sex)
    phone_number = models.CharField(max_length=16)
    address = models.TextField(blank=True)

    class Meta:
        ordering = ["last_name", "first_name"]
        verbose_name_plural = "people"
        indexes = [models.Index(fields=["last_name", "first_name"], name="person_name_idx")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(national_id__regex=r"^[0-9]{10}$"),
                name="person_national_id_10_digits",
            ),
        ]

    def __str__(self):
        return f"{self.first_name} {self.last_name}"


class Student(models.Model):
    person = models.OneToOneField(Person, on_delete=models.PROTECT, related_name="student")
    start_date = models.DateField()

    def __str__(self):
        return str(self.person)


class Teacher(models.Model):
    person = models.OneToOneField(Person, on_delete=models.PROTECT, related_name="teacher")
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_date__isnull=True)
                | models.Q(end_date__gte=models.F("start_date")),
                name="teacher_end_after_start",
            ),
        ]

    def __str__(self):
        return str(self.person)


class Staff(models.Model):
    person = models.OneToOneField(Person, on_delete=models.PROTECT, related_name="staff")
    responsibility = models.CharField(max_length=200)
    weekly_hours = models.PositiveSmallIntegerField()

    class Meta:
        verbose_name_plural = "staff"

    def __str__(self):
        return f"{self.person} ({self.responsibility})"
