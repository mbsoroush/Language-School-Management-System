"""Reproducible demo data: people, courses, enrollments, grades and attendance."""

import datetime
import random
from decimal import Decimal

from faker import Faker

from academics.models import Course, CourseSchedule, Enrollment, Language, TeacherLanguage
from attendance.models import AttendanceStatus, ClassSession, StudentAttendance
from people.models import Person, Student, Teacher

SEED_PREFIX = "99"  # demo national IDs start with this, so demo people are recognisable
LANGUAGES = ["English", "French", "German", "Spanish", "Italian", "Persian"]
WEEKDAYS = [5, 6, 0, 1, 2, 3]  # Saturday to Thursday (date.weekday() numbering)
START_TIMES = [datetime.time(h) for h in (9, 11, 14, 16, 18)]
SESSIONS_PER_COURSE = 12  # two weekly slots over six weeks


def seed_demo(students=60, teachers=8, courses=20, seed=42, today=None):
    """Create a demo dataset and return a dict of how many rows of each kind were made."""
    if Person.objects.filter(national_id__startswith=SEED_PREFIX).exists():
        raise ValueError("Demo data already exists; run `python manage.py flush` to start over.")
    today = today or datetime.date.today()
    rng = random.Random(seed)
    fake = Faker()
    fake.seed_instance(seed)

    languages = [Language.objects.get_or_create(name=name)[0] for name in LANGUAGES]
    used_ids = set()

    def make_person():
        while True:
            national_id = SEED_PREFIX + f"{rng.randrange(10**8):08d}"
            if national_id not in used_ids:
                used_ids.add(national_id)
                break
        female = rng.random() < 0.5
        return Person.objects.create(
            first_name=fake.first_name_female() if female else fake.first_name_male(),
            last_name=fake.last_name(),
            national_id=national_id,
            sex=Person.Sex.FEMALE if female else Person.Sex.MALE,
            phone_number="09" + f"{rng.randrange(10**9):09d}",
            address=fake.address().replace("\n", ", "),
        )

    teacher_objs = []
    teacher_languages = {}
    for index in range(teachers):
        start = today - datetime.timedelta(days=rng.randint(200, 2500))
        teacher = Teacher.objects.create(person=make_person(), start_date=start)
        chosen = {languages[index % len(languages)]}
        chosen.update(rng.sample(languages, rng.randint(0, 2)))
        for language in chosen:
            TeacherLanguage.objects.create(
                teacher=teacher,
                language=language,
                certificate=rng.choice(["IELTS", "TOEFL", "CELTA", "DELF", "Goethe", ""]),
            )
        teacher_objs.append(teacher)
        teacher_languages[teacher.pk] = chosen

    student_objs = [
        Student.objects.create(
            person=make_person(), start_date=today - datetime.timedelta(days=rng.randint(30, 1500))
        )
        for _ in range(students)
    ]

    taught = sorted(
        {lang for langs in teacher_languages.values() for lang in langs}, key=lambda x: x.name
    )
    course_objs, schedules = [], {}
    for _ in range(courses):
        language = rng.choice(taught)
        teacher = rng.choice([t for t in teacher_objs if language in teacher_languages[t.pk]])
        kind = rng.choices(["finished", "ongoing", "upcoming"], [0.65, 0.2, 0.15])[0]
        if kind == "finished":
            start = today - datetime.timedelta(days=rng.randint(50, 600))
        elif kind == "ongoing":
            start = today - datetime.timedelta(days=rng.randint(7, 35))
        else:
            start = today + datetime.timedelta(days=rng.randint(7, 60))
        course = Course.objects.create(
            language=language,
            teacher=teacher,
            semester=rng.randint(1, 4),
            start_date=start,
            end_date=start + datetime.timedelta(days=41),
            number_of_sessions=SESSIONS_PER_COURSE,
            capacity=rng.randint(8, 15),
        )
        days = rng.sample(WEEKDAYS, 2)
        slot_time = rng.choice(START_TIMES)
        for weekday in days:
            CourseSchedule.objects.create(course=course, weekday=weekday, start_time=slot_time)
        schedules[course.pk] = days
        course_objs.append(course)

    enrollments, session_rows = [], []
    enrolled = {}
    for course in course_objs:
        size = min(len(student_objs), rng.randint(max(3, course.capacity // 2), course.capacity))
        group = rng.sample(student_objs, size)
        enrolled[course.pk] = group
        finished = course.end_date < today
        for student in group:
            grade = None
            if finished:
                raw = min(20.0, max(0.0, rng.gauss(14, 3.5)))
                grade = (Decimal(str(round(raw * 4) / 4))).quantize(Decimal("0.01"))
            enrollments.append(Enrollment(course=course, student=student, grade=grade))
        day = course.start_date
        while day <= min(course.end_date, today):
            if day.weekday() in schedules[course.pk]:
                session_rows.append(
                    ClassSession(
                        course=course,
                        date=day,
                        teacher=course.teacher,
                        teacher_status=(
                            AttendanceStatus.PRESENT
                            if rng.random() < 0.97
                            else AttendanceStatus.ABSENT
                        ),
                    )
                )
            day += datetime.timedelta(days=1)
    Enrollment.objects.bulk_create(enrollments)
    ClassSession.objects.bulk_create(session_rows)

    # MySQL does not return primary keys from bulk_create, so read the sessions back.
    sessions = ClassSession.objects.filter(course__in=course_objs)
    attendance = [
        StudentAttendance(
            session=session,
            student=student,
            status=AttendanceStatus.PRESENT if rng.random() < 0.88 else AttendanceStatus.ABSENT,
        )
        for session in sessions
        for student in enrolled[session.course_id]
    ]
    StudentAttendance.objects.bulk_create(attendance, batch_size=1000)

    return {
        "teachers": len(teacher_objs),
        "students": len(student_objs),
        "courses": len(course_objs),
        "enrollments": len(enrollments),
        "sessions": len(session_rows),
        "attendance": len(attendance),
    }
