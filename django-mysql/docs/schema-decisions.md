# Schema decisions

Why the schema of the original course project (`original-course-project/project.sql`) was redesigned for the Django + MySQL 8.4 rebuild, and what each change fixes.

> Status: **accepted**. Open questions from the first draft are resolved in section 7.

## 1. What the legacy schema looks like

11 tables, `utf8` charset, `utf8_persian_ci` collation, **primary keys only: no foreign keys, no unique constraints, no check constraints**. All relationships were enforced by the Python script.

The legacy dump was loaded into a separate `legacy` database and inspected. Findings:

| Finding | Evidence | Consequence |
|---|---|---|
| Orphaned references exist | 2 of 7 students and 2 of 7 teachers have no matching row in `persons`; 2 of 9 enrollments reference no student | Without foreign keys, bad references went undetected. The import must report and skip them. |
| `class_teacher` is fully redundant | 0 classes where `class.Teacher` differs from `class_teacher` | Drop the table; use one foreign key on the class. |
| `class_student.Student_ID` references `student.Student_ID`, not `student.ID` | 0 matches on `student.ID`, 7 of 9 on `student.Student_ID` | `student` carries two identifiers (`ID` and `Student_ID`). One surrogate key is enough. |
| `National_ID` stored as `int` | Values are 7 to 9 digits long, none clipped | Iranian national codes are 10 digits and may start with `0`, so integer storage loses leading zeros. Store as a string. |
| Free-text categories | `Sex`: man/woman. `Days`: Saturday to Thursday. `Attendance`: Present/Absent. Languages typed by hand (e.g. a misspelled "Persion" in `student`) | Use choices and a `Language` table. |
| `class.Term` holds large codes (2001 to 2029) while `student.Passed_Term` holds 1 to 7 | "Term" means semester (section 7) | Modelled as `Course.semester`. Legacy values are copied as-is; the sample data is not realistic. |
| Grades range 10 to 20 | `class_student.Grade` | 0 to 20 scale. |
| Very small dataset | 13 persons, 8 classes, 9 enrollments, 8 roll-call rows | `seed_demo` generates a larger realistic dataset. |

## 2. Target model

Apps: `people`, `academics`, `attendance`.

| Legacy | New | Notes |
|---|---|---|
| `persons` | `people.Person` | `national_id` is `CharField(10)`, unique, digits only. `sex` uses choices. |
| `student` | `people.Student` | OneToOne to `Person`. Drops `Learn_Language` and `Passed_Term` (derived from enrollments). |
| `teacher` | `people.Teacher` | OneToOne to `Person`. `end_date` is nullable (current staff have no end date). |
| `responsible` | `people.Staff` | OneToOne to `Person`: responsibility, weekly hours. |
| `teacher_languages` | `academics.TeacherLanguage` | Unique (teacher, language). Keeps certificate. |
| free-text languages (5 places) | `academics.Language` | Unique name. Referenced by foreign key everywhere. |
| `class` + `class_teacher` | `academics.Course` | `teacher` foreign key (nullable), `semester`, dates, `number_of_sessions`, new `capacity` field (used for the concurrency phase). |
| `class_days` | `academics.CourseSchedule` | Weekday (0 to 6) and start time. Unique (course, weekday, start_time). |
| `class_student` | `academics.Enrollment` | Unique (course, student). Grade is nullable until graded. |
| `roll_call_teacher` | `attendance.ClassSession` | One row per course and date, with the teacher and the teacher's attendance status. Unique (course, date). |
| `roll_call_student` | `attendance.StudentAttendance` | Unique (session, student). Status choices. |

## 3. Constraints enforced by the database

- `Person.national_id`: unique, exactly 10 digits (validator plus check constraint).
- `Course`: `end_date >= start_date`, `number_of_sessions > 0`, `capacity > 0`.
- `CourseSchedule.weekday` between 0 and 6.
- `Enrollment`: unique (course, student); `grade` between 0 and 20 or null.
- `ClassSession`: unique (course, date).
- `StudentAttendance`: unique (session, student).
- All foreign keys use explicit `on_delete` behaviour: `PROTECT` for people and languages that other rows depend on, `CASCADE` for child rows such as schedules and attendance.

## 4. Derived data (not stored)

- Semesters passed by a student: count of their enrollments with a grade at or above the pass mark (10 on the 0 to 20 scale).
- Class size, average grade, attendance rate: computed by queries in the reports layer.

## 5. Character set

`utf8mb4` everywhere (the legacy `utf8` is MySQL's 3-byte subset). Default collation unless Persian-specific sorting turns out to matter; `utf8mb4` Persian collations can be checked with `SHOW COLLATION LIKE 'utf8mb4_persian%'`.

## 6. Legacy import rules

- Source: the `legacy` database, created from a patched copy of the dump (the original file lacks a closing `;` after one `INSERT` and does not load as-is; the original is kept untouched).
- Rows whose references cannot be resolved are **skipped and written to an import report**, never invented. Rows that depend on a skipped row (for example enrollments or attendance of a skipped student) are skipped too, with the reason recorded.
- National IDs are zero-padded to 10 digits and flagged in the report.
- Free-text languages are mapped to `Language` rows (case and spelling normalised).
- The command is idempotent: running it twice produces the same result.

## 7. Resolved questions

1. **Term** means semester. It is stored as `Course.semester`, a positive integer. `student.Passed_Term` becomes a derived value.
2. **Grades** use a 0 to 20 scale, and **10 is the pass mark** (a constant in the code, not a magic number in queries).
3. **National IDs** in the legacy data are not real. The new schema requires exactly 10 digits; legacy values shorter than 10 digits are left-padded with zeros during import and flagged in the report. The Iranian checksum is not enforced, because the sample data would fail it.
4. **Orphan rows** (2 students and 2 teachers without a person row, 2 enrollments without a student): skipped and reported, never repaired with invented data. This keeps the new database fully consistent, and a test asserts the exact imported and skipped counts.
