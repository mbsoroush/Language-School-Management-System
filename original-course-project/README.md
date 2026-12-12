> **About this folder.** This is my original project for the Database course in my Bachelor's in Computer Engineering: a command-line application over an 11-table MySQL schema. It is kept exactly as I put it on GitHub back then and is not maintained. The rebuild with Django ORM, MySQL 8.4 and Docker is in [`../django-mysql`](../django-mysql). Two things I learned about this version later: its schema has no foreign keys (all relationships were enforced only by the Python code), and `project.sql` does not load as shipped, because one `INSERT` lacks its closing semicolon and two rows share a primary key.

---

# 🎓 Language Class Management

![Python](https://img.shields.io/badge/Python-3.x-blue?logo=python&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL%20%2F%20MariaDB-database-4479A1?logo=mysql&logoColor=white)
![CLI](https://img.shields.io/badge/interface-command--line-lightgrey)

A command-line system, built with **Python** and **MySQL/MariaDB**, for managing a language-education institute. It stores classes, teachers and students and the links between them: enrolment, schedules, attendance (roll call) and grades.

## ✨ Features

The program opens with a role menu, and each role gets its own set of actions.

| Role | What they can do |
|---|---|
| **Responsible** (administrator) | Add classes · register teachers and students · assign a teacher or a student to a class · change a class ID, day or time · take roll call for teachers and students |
| **Teacher** | Grade students · take student roll call · view their teaching history (classes taught and sessions attended) |
| **Student** | View their classes per term (days, times, dates, grade) · view all grades · view their learning history and attendance |

## 🗄️ Database

The schema is in `project.sql` (a phpMyAdmin dump of a database named `project`, with sample data included). It has 11 tables:

| Table | Purpose |
|---|---|
| `persons` | Shared personal details (name, national ID, sex, phone, address) |
| `teacher` / `teacher_languages` | Teacher employment dates, and the languages and certificates they hold |
| `student` | Learning language, passed terms and start date |
| `class` | Class ID, language, teacher, start and finish dates, number of sessions, term |
| `class_days` | Weekday and start time of each class |
| `class_teacher` / `class_student` | Teacher and student assignments per term (`class_student` also stores the grade) |
| `roll_call_teacher` / `roll_call_student` | Attendance records |
| `responsible` | Administrative staff and their responsibilities |

![ER diagram](Languageclass.jpg)

## 📁 Repository Structure

```
.
├── Languageclass.py    # Command-line application
├── project.sql         # Database schema and sample data
├── Languageclass.jpg   # ER diagram
└── README.md
```

## 🚀 Getting Started

### Prerequisites
- Python 3
- MySQL or MariaDB (the dump was exported from MariaDB 10.4)
- The MySQL connector for Python

```bash
pip install mysql-connector-python
```

### Setup

1. Clone the repository:
   ```bash
   git clone https://github.com/mbsoroush/LanguageClassManagement.git
   cd LanguageClassManagement
   ```
2. Create the database and import the schema and sample data:
   ```bash
   mysql -u root -p -e "CREATE DATABASE project CHARACTER SET utf8 COLLATE utf8_persian_ci;"
   mysql -u root -p project < project.sql
   ```
3. Open `Languageclass.py` and set your own connection details at the top:
   ```python
   conn = mysql.connector.connect(
       host='localhost',
       database='project',
       user='root',
       password='YOUR_PASSWORD'
   )
   ```
4. Run the app:
   ```bash
   python Languageclass.py
   ```
