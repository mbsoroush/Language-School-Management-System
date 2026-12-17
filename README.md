# 📝 Language School Management System

![CI](https://github.com/mbsoroush/Language-School-Management-System/actions/workflows/ci.yml/badge.svg)

A database-focused Django project: a language school's students, teachers, courses, enrollments, grades and attendance, built on **MySQL 8.4** and the **Django ORM**. It is a ground-up rebuild of the project I wrote for the Database course of my Bachelor's in Computer Engineering (kept unchanged in [`original-course-project/`](original-course-project/)).

I work mostly in data science and MLOps with PostgreSQL. I built this project to get hands-on depth with MySQL and the Django ORM, so the emphasis is on the data layer: schema design, constraints, queries, transactions and performance. The interface is intentionally the Django admin, not a custom front end.

## What it demonstrates

| Area | What is in the repo |
|---|---|
| **Schema design** | Redesigned from an 11-table schema with no foreign keys. Constraints are enforced by the database itself (unique, check, foreign keys with explicit `on_delete`). Decisions are written up in [`docs/schema-decisions.md`](django-mysql/docs/schema-decisions.md). |
| **Data migration** | `import_legacy` loads the original database, fixes what it can, **skips and reports** what it cannot, and is idempotent. |
| **ORM and SQL side by side** | Four reports, each written with the ORM **and** as raw SQL; tests assert both return identical rows. |
| **Transactions and concurrency** | Enrollment under a capacity limit using `select_for_update()`. A test proves the naive version overbooks, and the locked version does not. |
| **Performance** | An N+1 problem fixed with `select_related` / `prefetch_related`, and `EXPLAIN ANALYZE` before and after adding indexes. |
| **Engineering** | 85 tests against real MySQL, ruff, GitHub Actions CI with a MySQL service container, reproducible demo data. |

## Screenshots

The back office is the Django admin, customised with annotated columns, inlines and actions.

| Courses: enrolled and seats left | A course with its roster |
|---|---|
| ![Courses](django-mysql/docs/screenshots/courses.png) | ![Course roster](django-mysql/docs/screenshots/course-roster.png) |

| Sessions: bulk "mark present" action | A student with grades |
|---|---|
| ![Sessions](django-mysql/docs/screenshots/sessions-action.png) | ![Student](django-mysql/docs/screenshots/student-grades.png) |

## Quick start

Requirements: Docker, a recent Python 3 (developed on 3.15), and (on macOS) `brew install pkg-config mysql-client` so `mysqlclient` can compile.

```bash
cd django-mysql
cp .env.example .env          # then put your own passwords in .env
docker compose up -d          # MySQL 8.4 on 127.0.0.1:3306
python3 -m venv .venv && source .venv/bin/activate
export PATH="$(brew --prefix mysql-client)/bin:$PATH"
export PKG_CONFIG_PATH="$(brew --prefix mysql-client)/lib/pkgconfig"
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo            # about 60 students, 20 courses, 1,500 attendance rows
python manage.py createsuperuser
python manage.py runserver            # http://127.0.0.1:8000/admin/
```

To let Django create its test database, grant the application user rights on `test_%` once (the password comes from the container's own environment):

```bash
docker compose exec -T db sh -c 'mysql -u root -p"$MYSQL_ROOT_PASSWORD"' <<'SQL'
GRANT ALL PRIVILEGES ON `test\_%`.* TO 'language_app'@'%';
FLUSH PRIVILEGES;
SQL
pytest
```

<details>
<summary>Troubleshooting: "Access denied" after changing passwords</summary>

MySQL reads `MYSQL_PASSWORD` and `MYSQL_ROOT_PASSWORD` only when it first initialises an **empty** data volume. Editing `.env` later does not change them inside the database. Also, variables exported in your shell take priority over `.env` for both Docker Compose and `python-dotenv`; check with `env | grep MYSQL_`. For a clean start while the database holds nothing you need, run `docker compose down -v && docker compose up -d`.

</details>

## Data model

```mermaid
erDiagram
    PERSON ||--o| STUDENT : "may be"
    PERSON ||--o| TEACHER : "may be"
    PERSON ||--o| STAFF : "may be"
    LANGUAGE ||--o{ TEACHER_LANGUAGE : "certified in"
    TEACHER ||--o{ TEACHER_LANGUAGE : "holds"
    LANGUAGE ||--o{ COURSE : "taught as"
    TEACHER |o--o{ COURSE : "teaches"
    COURSE ||--o{ COURSE_SCHEDULE : "meets on"
    COURSE ||--o{ ENROLLMENT : "has"
    STUDENT ||--o{ ENROLLMENT : "takes"
    COURSE ||--o{ CLASS_SESSION : "held as"
    TEACHER |o--o{ CLASS_SESSION : "gives"
    CLASS_SESSION ||--o{ STUDENT_ATTENDANCE : "records"
    STUDENT ||--o{ STUDENT_ATTENDANCE : "has"

    PERSON {
        string national_id UK "exactly 10 digits"
        string first_name
        string last_name
        string sex
    }
    COURSE {
        int semester
        date start_date
        date end_date
        int number_of_sessions
        int capacity
    }
    ENROLLMENT {
        decimal grade "0 to 20, null until graded"
    }
    CLASS_SESSION {
        date date
        string teacher_status
    }
    STUDENT_ATTENDANCE {
        string status "present or absent"
    }
```

Unique constraints: `(course, student)` on enrollments, `(course, date)` on sessions, `(session, student)` on attendance, `(course, weekday, start_time)` on schedules. Check constraints cover national ID format, date order, positive counts, and grades between 0 and 20.

## Importing the original data

The original database had no foreign keys, so nothing had ever checked its references. The importer reads the old dump (loaded into a separate `legacy` database), and the report it prints is a real list of defects it found:

- 13 rows were skipped: students and teachers with no matching person, enrollments pointing at students that do not exist, and rows referring to a course (1008) that is missing.
- All 13 national IDs were shorter than 10 digits (leading zeros lost), so they are zero-padded and flagged.
- Two teacher roll-call rows shared a primary key, and one `INSERT` in the dump has no closing semicolon, so the dump does not load as shipped. The importer keys sessions by course and date instead of trusting the old IDs.

```bash
python manage.py import_legacy --dry-run   # run everything, then roll back
python manage.py import_legacy
```

## Reports: ORM and SQL side by side

`reports/queries.py` contains four reports, each as an ORM version and a raw SQL version. `pytest` runs both on the same data and asserts the rows are identical.

```python
# ORM
Course.objects.annotate(
    enrolled=Count("enrollments"),
    graded=Count("enrollments__grade"),
    passed=Count("enrollments", filter=Q(enrollments__grade__gte=PASS_GRADE)),
    avg_grade=Avg("enrollments__grade"),
)
```

```sql
-- the same report in SQL
SELECT c.id, l.name, c.semester,
       COUNT(e.id) AS enrolled,
       COUNT(e.grade) AS graded,
       COUNT(CASE WHEN e.grade >= 10 THEN 1 END) AS passed,
       AVG(e.grade) AS avg_grade
FROM academics_course c
JOIN academics_language l ON l.id = c.language_id
LEFT JOIN academics_enrollment e ON e.course_id = c.id
GROUP BY c.id, l.name, c.semester;
```

| Report | Technique |
|---|---|
| `course_summary` | conditional aggregation |
| `grade_ranking` | window function (`RANK() OVER`), top N per course |
| `student_overview` | correlated subquery, `EXISTS`, and `COUNT(DISTINCT ...)` to avoid join fan-out |
| `teacher_workload` | several one-to-many joins at once |

```bash
python manage.py report course_summary --engine orm
python manage.py report course_summary --engine sql
```

## Concurrency

A `CHECK` constraint cannot count rows, so a course's capacity is protected with a row lock. `enroll_student()` runs `SELECT ... FOR UPDATE` on the course, so enrollments for the same course take turns while other courses are not blocked.

The tests (`academics/tests/test_enrollment_service.py`) run real threads against MySQL:

- 8 students racing for 3 seats, repeated on fresh courses: exactly 3 succeed, 5 get `CourseFull`.
- The same student enrolling twice at once gets a clean `AlreadyEnrolled`, not a database error.
- A deliberately naive version without the lock seats 3 people in a course of 2, which documents the bug the lock prevents.

## Performance

Measured with `python manage.py perf_demo` on MySQL 8.4 (Docker, on a MacBook) after `seed_demo --scale 100`: about 7,000 people, 18,000 sessions and 155,000 attendance rows.

| Scenario | Without | With |
|---|---|---|
| Rosters of 50 courses (N+1 vs `select_related` / `prefetch_related`) | 1,089 queries, 376 ms | 2 queries, 7.0 ms |
| Attendance in a two-week window (index on `ClassSession.date`) | 2.75 ms | 1.11 ms (plan cost 1831 → 92) |
| People by last-name prefix, sorted (index on `last_name, first_name`) | 0.85 ms (table scan and sort) | 0.37 ms (index range scan, no sort) |

The index timings are small at this size; the `EXPLAIN ANALYZE` plans show the real change. Two lessons from measuring: run `ANALYZE TABLE` after bulk loads (stale statistics made MySQL ignore a new index at first), and check what the optimizer already used before claiming an index helped (the date query was a covering index scan, not a full table scan, before the new index).

## Project layout

```
.
├── django-mysql/              the Django + MySQL project
│   ├── config/                settings, urls, database router
│   ├── people/                Person, Student, Teacher, Staff
│   ├── academics/             Language, Course, Enrollment, services, selectors, seeding
│   ├── attendance/            ClassSession, StudentAttendance
│   ├── reports/               ORM + SQL reports, perf_demo
│   ├── legacy_import/         importer for the original database
│   ├── docs/                  schema decisions, screenshots
│   └── docker-compose.yml     MySQL 8.4
├── original-course-project/   my original Bachelor's Database course project (unchanged)
└── .github/workflows/ci.yml   lint, migrations check, tests on MySQL 8.4
```

## Testing and CI

`pytest` runs 85 tests against a real MySQL server: constraint tests, importer tests, report equivalence, concurrency, admin pages and actions. GitHub Actions runs the same suite on every push against a MySQL 8.4 service container, along with `ruff`, `manage.py check` and a check that no model change is missing a migration.

## Project history

The first version was my Database course project: a Python command-line application over an 11-table MySQL schema. It lives in [`original-course-project/`](original-course-project/) exactly as I put it on GitHub back then, and the Git tag `v1-course-project` marks that state of the repository. This rebuild keeps the same domain but replaces the schema, the data access layer and the tooling.

Demo data is generated with Faker and is entirely fictional.

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.
