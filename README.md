# Examination Management Portal (EMP)
*IITM BS Degree &mdash; Modern Application Development I (MAD-1)*

A clean, beginner-friendly web application built with **Flask**, **Flask-SQLAlchemy**, **SQLite**, and **Bootstrap 5**.

---

## 1. Project Overview & Structure
The project follows the simple, standard MAD-1 layout:
- `app.py`: Contains all application routes, authentication logic, and role checks.
- `models.py`: Database tables and relationships defined using Flask-SQLAlchemy.
- `config.py`: Database configuration and secret key.
- `seed.py`: Script to populate sample demonstration data (Admin, Examiner, Student, Courses, Exams).
- `templates/`: HTML templates styled cleanly with Bootstrap 5.
- `static/`: Local Bootstrap CSS/JS assets (100% offline runnable).
- `tests/`: Automated unit tests using Python's standard `unittest`.

---

## 2. Setup & Installation

From this folder, activate the virtual environment:

```bash
# On macOS / Linux:
source .venv/bin/activate

# Install dependencies:
pip install -r requirements.txt
```

---

## 3. Seed Sample Data (Optional)

The database schema and the pre-existing Admin user are created automatically when you run the application. To populate sample courses, exams, and test accounts:

```bash
python seed.py
```

### Pre-Configured Test Accounts:
- **Admin (Superuser):** `admin@emp.iitm.ac.in` / `Admin@EMP2026`
- **Approved Examiner:** `examiner1@iitm.ac.in` / `Examiner@123`
- **Pending Examiner:** `pending@iitm.ac.in` / `Examiner@123` (needs Admin approval)
- **Student:** `student1@study.iitm.ac.in` / `Student@123`

---

## 4. Run the Application

```bash
python app.py
```

Open your browser at <http://127.0.0.1:5001/>.

---

## 5. Run Automated Tests

```bash
python -m unittest discover tests -v
```
