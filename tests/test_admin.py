import os, tempfile
os.environ.setdefault("DATABASE_URI", "sqlite:///" + os.path.join(tempfile.gettempdir(), "emp_test_isolated.db"))

import unittest
from app import app, db
from models import User, Course, Examination, RubricCriterion, ExamExaminer
from werkzeug.security import generate_password_hash

class TestAdminOperations(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

        with app.app_context():
            db.create_all()
            admin = User.query.filter_by(role="admin").first()
            if not admin:
                admin = User(
                    full_name="System Administrator",
                    email="admin@emp.iitm.ac.in",
                    password=generate_password_hash("Admin@EMP2026"),
                    role="admin",
                    approved=True,
                    is_active=True,
                )
                db.session.add(admin)

            # Add pending examiner if not present
            if not User.query.filter_by(email="pending_ex@iitm.ac.in").first():
                pending_ex = User(
                    full_name="Prof. Pending",
                    email="pending_ex@iitm.ac.in",
                    password=generate_password_hash("Pass123"),
                    role="examiner",
                    approved=False,
                    is_active=True,
                    department="Computer Science",
                )
                db.session.add(pending_ex)

            # Add student if not present
            if not User.query.filter_by(email="alice@study.iitm.ac.in").first():
                student = User(
                    full_name="Alice Student",
                    email="alice@study.iitm.ac.in",
                    password=generate_password_hash("Pass123"),
                    role="student",
                    approved=True,
                    is_active=True,
                    roll_number="24F1001",
                    department="Data Science",
                )
                db.session.add(student)

            db.session.commit()

        # Log in as admin
        self.client.post("/login", data={
            "email": "admin@emp.iitm.ac.in",
            "password": "Admin@EMP2026",
        })

    def tearDown(self):
        with app.app_context():
            db.session.remove()
            db.drop_all()

    def test_course_crud(self):
        """Admin can create, edit, search, and delete courses."""
        # 1. Add course
        resp = self.client.post("/admin/courses/add", data={
            "course_code": "CS1001",
            "course_name": "Intro to Programming",
            "description": "Python basics",
            "status": "active",
        }, follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"CS1001", resp.data)

        with app.app_context():
            course = Course.query.filter_by(course_code="CS1001").first()
            self.assertIsNotNone(course)
            course_id = course.id

        # 2. Edit course
        edit_resp = self.client.post(f"/admin/courses/edit/{course_id}", data={
            "course_name": "Intro to Python Programming",
            "description": "Updated description",
            "status": "active",
        }, follow_redirects=True)
        self.assertEqual(edit_resp.status_code, 200)
        self.assertIn(b"Intro to Python Programming", edit_resp.data)

        # 3. Search course
        search_resp = self.client.get("/admin/courses?q=Python")
        self.assertIn(b"CS1001", search_resp.data)

        # 4. Delete course
        del_resp = self.client.post(f"/admin/courses/delete/{course_id}", follow_redirects=True)
        self.assertEqual(del_resp.status_code, 200)
        self.assertIn(b"Course deleted successfully", del_resp.data)

    def test_examination_and_rubrics_management(self):
        """Admin can create examination, configure rubrics, and toggle timelines."""
        with app.app_context():
            course = Course(course_code="CS2001", course_name="Modern App Dev I", status="active")
            db.session.add(course)
            db.session.commit()
            course_id = course.id

        # Create exam
        resp = self.client.post("/admin/examinations/add", data={
            "course_id": course_id,
            "exam_name": "MAD-1 Project Viva",
            "exam_type": "Viva",
            "duration_minutes": "30",
            "max_marks": "100",
            "slot_creation_start": "2026-10-01",
            "slot_creation_end": "2026-11-20",
            "slot_booking_start": "2026-10-15",
            "slot_booking_end": "2026-11-25",
            "status": "Booking Open",
        }, follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"MAD-1 Project Viva", resp.data)

        with app.app_context():
            exam = Examination.query.filter_by(exam_name="MAD-1 Project Viva").first()
            self.assertIsNotNone(exam)
            exam_id = exam.id

        # Add Rubric
        rubric_resp = self.client.post(f"/admin/examinations/{exam_id}/rubrics", data={
            "criterion_name": "Code Architecture",
            "max_marks": "40",
            "weightage": "40",
            "description": "Flask structure and routes",
        }, follow_redirects=True)
        self.assertEqual(rubric_resp.status_code, 200)
        self.assertIn(b"Code Architecture", rubric_resp.data)

        # Toggle timelines
        toggle_resp = self.client.get(f"/admin/examinations/toggle_slot_creation/{exam_id}", follow_redirects=True)
        self.assertIn(b"Slot creation is now", toggle_resp.data)

    def test_examiner_approval_and_assignment(self):
        """Admin can approve pending examiner and assign them to an exam."""
        with app.app_context():
            pending = User.query.filter_by(email="pending_ex@iitm.ac.in").first()
            pending_id = pending.id

            course = Course(course_code="CS3001", course_name="Algorithms", status="active")
            db.session.add(course)
            db.session.commit()

            exam = Examination(
                course_id=course.id,
                exam_name="Algo Viva",
                exam_type="Viva",
                duration_minutes=20,
                max_marks=50,
                slot_creation_start="2026-10-01",
                slot_creation_end="2026-11-20",
                slot_booking_start="2026-10-15",
                slot_booking_end="2026-11-25",
            )
            db.session.add(exam)
            db.session.commit()
            exam_id = exam.id

        # Approve examiner
        approve_resp = self.client.get(f"/admin/examiners/approve/{pending_id}", follow_redirects=True)
        self.assertEqual(approve_resp.status_code, 200)
        self.assertIn(b"has been approved successfully", approve_resp.data)

        # Assign examiner to exam
        assign_resp = self.client.post(f"/admin/examinations/{exam_id}/assign", data={
            "examiner_ids": [str(pending_id)],
        }, follow_redirects=True)
        self.assertEqual(assign_resp.status_code, 200)
        self.assertIn(b"Examiner assignments updated", assign_resp.data)

    def test_admin_can_view_all_slots(self):
        """Admin can view the master list of all examination slots across all exams."""
        resp = self.client.get("/admin/slots", follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"All Examination Slots", resp.data)


if __name__ == "__main__":
    unittest.main()
