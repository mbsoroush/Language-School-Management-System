import datetime
from itertools import count

import pytest

from academics.models import Course, Language
from people.models import Person, Student, Teacher


@pytest.fixture
def make_person(db):
    counter = count(1)

    def _make(**kwargs):
        n = next(counter)
        defaults = {
            "first_name": "Test",
            "last_name": f"Person{n}",
            "national_id": f"{n:010d}",
            "sex": Person.Sex.FEMALE,
            "phone_number": "09120000000",
        }
        return Person.objects.create(**{**defaults, **kwargs})

    return _make


@pytest.fixture
def student(make_person):
    return Student.objects.create(person=make_person(), start_date=datetime.date(2024, 1, 1))


@pytest.fixture
def teacher(make_person):
    return Teacher.objects.create(person=make_person(), start_date=datetime.date(2020, 1, 1))


@pytest.fixture
def language(db):
    return Language.objects.create(name="English")


@pytest.fixture
def course(language, teacher):
    return Course.objects.create(
        language=language,
        teacher=teacher,
        semester=1,
        start_date=datetime.date(2025, 1, 1),
        end_date=datetime.date(2025, 3, 1),
        number_of_sessions=12,
        capacity=2,
    )
