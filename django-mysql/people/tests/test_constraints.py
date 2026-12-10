import datetime

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from people.models import Person, Teacher


def test_national_id_must_be_10_characters(make_person):
    with pytest.raises(IntegrityError), transaction.atomic():
        make_person(national_id="12345")


def test_national_id_must_be_digits(make_person):
    with pytest.raises(IntegrityError), transaction.atomic():
        make_person(national_id="abcdefghij")


def test_national_id_is_unique(make_person):
    make_person(national_id="1234567890")
    with pytest.raises(IntegrityError), transaction.atomic():
        make_person(national_id="1234567890")


def test_validator_rejects_bad_national_id_before_the_database():
    person = Person(first_name="A", last_name="B", national_id="123", sex="F", phone_number="1")
    with pytest.raises(ValidationError):
        person.full_clean()


def test_teacher_cannot_end_before_start(make_person):
    with pytest.raises(IntegrityError), transaction.atomic():
        Teacher.objects.create(
            person=make_person(),
            start_date=datetime.date(2024, 5, 1),
            end_date=datetime.date(2024, 1, 1),
        )


def test_teacher_end_date_is_optional(make_person):
    teacher = Teacher.objects.create(person=make_person(), start_date=datetime.date(2024, 1, 1))
    assert teacher.end_date is None
