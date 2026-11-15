import unittest
from datetime import date, timedelta

from werkzeug.security import generate_password_hash

import os, tempfile
os.environ.setdefault("DATABASE_URI", "sqlite:///" + os.path.join(tempfile.gettempdir(), "emp_test_isolated.db"))
from app import app, db
from models import (
    Booking,
    Course,
    CriterionScore,
    Evaluation,
    Examination,
    ExaminationSlot,
    RubricCriterion,
    User,
)


class TestEvaluationsAndResults(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

        today = date.today()
        self.yesterday = (today - timedelta(days=1)).strftime("%Y-%m-%d")
        self.tomorrow = (today + timedelta(days=1)).strftime("%Y-%m-%d")
        self.next_week = (today + timedelta(days=7)).strftime("%Y-%m-%d")

        with app.app_context():
            db.drop_all()
            db.create_all()
            db.session.execute(
                db.text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_active_student_exam_booking "
                    "ON bookings(student_id, examination_id) WHERE status = 'Booked'"
                )
            )

            admin = User(
                full_name="System Admin",
                email="admin@emp.iitm.ac.in",
                password=generate_password_hash("Admin@EMP2026"),
                role="admin",
                approved=True,
                is_active=True,
            )
            ex1 = User(
                full_name="Examiner One",
                email="ex1@iitm.ac.in",
                password=generate_password_hash("Pass123"),
                role="examiner",
                approved=True,
                is_active=True,
                department="CS",
            )
            ex2 = User(
                full_name="Examiner Two",
                email="ex2@iitm.ac.in",
                password=generate_password_hash("Pass123"),
                role="examiner",
                approved=True,
                is_active=True,
                department="CS",
            )
            st1 = User(
                full_name="Student One",
                email="st1@study.iitm.ac.in",
                password=generate_password_hash("Pass123"),
                role="student",
                approved=True,
                is_active=True,
                roll_number="24F1001",
            )
            st2 = User(
                full_name="Student Two",
                email="st2@study.iitm.ac.in",
                password=generate_password_hash("Pass123"),
                role="student",
                approved=True,
                is_active=True,
                roll_number="24F1002",
            )
            db.session.add_all([admin, ex1, ex2, st1, st2])
            db.session.flush()

            course = Course(course_code="CS3001", course_name="Deep Learning Viva", status="active")
            db.session.add(course)
            db.session.flush()

            exam = Examination(
                course_id=course.id,
                exam_name="Term End Project Viva",
                exam_type="Viva",
                duration_minutes=30,
                max_marks=50.0,
                slot_creation_start=self.yesterday,
                slot_creation_end=self.next_week,
                slot_booking_start=self.yesterday,
                slot_booking_end=self.next_week,
                status="Booking Open",
                slot_creation_open=True,
                slot_booking_open=True,
                results_published=False,
            )
            db.session.add(exam)
            db.session.flush()

            r1 = RubricCriterion(
                examination_id=exam.id,
                criterion_name="Code Understanding",
                max_marks=30.0,
                weightage=60.0,
                description="Explains architecture and implementation clearly",
            )
            r2 = RubricCriterion(
                examination_id=exam.id,
                criterion_name="Q&A & Concepts",
                max_marks=20.0,
                weightage=40.0,
                description="Answers conceptual viva questions accurately",
            )
            db.session.add_all([r1, r2])
            db.session.flush()

            slot1 = ExaminationSlot(
                examination_id=exam.id,
                examiner_id=ex1.id,
                slot_date=self.tomorrow,
                start_time="10:00",
                end_time="10:30",
                max_capacity=2,
                available_seats=1,
                status="Available",
            )
            db.session.add(slot1)
            db.session.flush()

            b1 = Booking(
                student_id=st1.id,
                slot_id=slot1.id,
                examination_id=exam.id,
                status="Booked",
            )
            b_cancelled = Booking(
                student_id=st2.id,
                slot_id=slot1.id,
                examination_id=exam.id,
                status="Cancelled",
            )
            db.session.add_all([b1, b_cancelled])
            db.session.commit()

            self.exam_id = exam.id
            self.r1_id = r1.id
            self.r2_id = r2.id
            self.b1_id = b1.id
            self.b_cancelled_id = b_cancelled.id

    def tearDown(self):
        with app.app_context():
            db.session.remove()
            db.drop_all()

    def _login(self, email, password="Pass123"):
        self.client.get("/logout", follow_redirects=True)
        return self.client.post(
            "/login",
            data={"email": email, "password": password},
            follow_redirects=True,
        )

    def test_examiner_ownership_and_rubric_validation(self):
        """Only slot owner can evaluate; out-of-range marks and cancelled bookings are rejected."""
        # Examiner Two cannot evaluate Examiner One's slot booking
        self._login("ex2@iitm.ac.in")
        other_get = self.client.get(f"/examiner/evaluate/{self.b1_id}", follow_redirects=True)
        self.assertIn(b"only evaluate students in your own assigned slots", other_get.data)

        other_post = self.client.post(
            f"/examiner/evaluate/{self.b1_id}",
            data={
                f"marks_{self.r1_id}": "20",
                f"marks_{self.r2_id}": "15",
                "remarks": "Unauthorized attempt",
            },
            follow_redirects=True,
        )
        self.assertIn(b"only evaluate students in your own assigned slots", other_post.data)

        # Examiner One cannot evaluate a cancelled booking
        self._login("ex1@iitm.ac.in")
        cancelled_resp = self.client.post(
            f"/examiner/evaluate/{self.b_cancelled_id}",
            data={
                f"marks_{self.r1_id}": "20",
                f"marks_{self.r2_id}": "15",
                "remarks": "Should fail",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Cancelled bookings cannot be evaluated", cancelled_resp.data)

        # Examiner One cannot submit marks exceeding criterion max_marks
        over_marks = self.client.post(
            f"/examiner/evaluate/{self.b1_id}",
            data={
                f"marks_{self.r1_id}": "35",
                f"marks_{self.r2_id}": "10",
                "remarks": "Exceeds max",
            },
            follow_redirects=True,
        )
        self.assertIn(b"must be between 0 and 30.0", over_marks.data)

    def test_evaluation_submission_privacy_and_admin_publish(self):
        """Evaluation computes total & sets Completed; student sees results ONLY after Admin publishes."""
        self._login("ex1@iitm.ac.in")
        save_resp = self.client.post(
            f"/examiner/evaluate/{self.b1_id}",
            data={
                f"marks_{self.r1_id}": "26.5",
                f"marks_{self.r2_id}": "18",
                "remarks": "Strong implementation and clear explanation.",
            },
            follow_redirects=True,
        )
        self.assertEqual(save_resp.status_code, 200)
        self.assertIn(b"Evaluation saved for Student One (44.5 / 50.0)", save_resp.data)

        with app.app_context():
            booking = db.session.get(Booking, self.b1_id)
            ev = Evaluation.query.filter_by(booking_id=self.b1_id).first()
            self.assertEqual(booking.status, "Completed")
            self.assertIsNotNone(ev)
            self.assertEqual(ev.total_marks, 44.5)
            self.assertEqual(CriterionScore.query.filter_by(evaluation_id=ev.id).count(), 2)
            ev_id = ev.id

        # Update evaluation marks and verify recalculation
        update_resp = self.client.post(
            f"/examiner/evaluate/{self.b1_id}",
            data={
                f"marks_{self.r1_id}": "28",
                f"marks_{self.r2_id}": "19",
                "remarks": "Updated after bonus Q&A.",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Evaluation saved for Student One (47.0 / 50.0)", update_resp.data)

        # Privacy Rule: while results_published=False, student cannot view marks on /student/results or detail route
        self._login("st1@study.iitm.ac.in")
        hidden_list = self.client.get("/student/results")
        self.assertEqual(hidden_list.status_code, 200)
        self.assertIn(b"No published examination results", hidden_list.data)
        self.assertNotIn(b"Updated after bonus", hidden_list.data)
        self.assertNotIn(b"47.0", hidden_list.data)

        hidden_detail = self.client.get(f"/student/results/{ev_id}", follow_redirects=True)
        self.assertIn(b"have not been published yet", hidden_detail.data)
        self.assertNotIn(b"47.0", hidden_detail.data)

        # Admin publishes results
        self._login("admin@emp.iitm.ac.in", "Admin@EMP2026")
        pub_resp = self.client.post(f"/admin/examinations/toggle_results/{self.exam_id}", follow_redirects=True)
        self.assertEqual(pub_resp.status_code, 200)
        self.assertIn(b"Results are now PUBLISHED", pub_resp.data)

        # Student One now sees score, criterion breakdown, and remarks
        self._login("st1@study.iitm.ac.in")
        shown_list = self.client.get("/student/results")
        self.assertEqual(shown_list.status_code, 200)
        self.assertIn(b"Term End Project Viva", shown_list.data)
        self.assertIn(b"47.0 / 50.0", shown_list.data)
        self.assertIn(b"Code Understanding", shown_list.data)
        self.assertIn(b"Updated after bonus Q&amp;A.", shown_list.data)

        # Student Two cannot view Student One's result detail
        self._login("st2@study.iitm.ac.in")
        other_student = self.client.get(f"/student/results/{ev_id}", follow_redirects=True)
        self.assertIn(b"Result not found or access denied", other_student.data)


if __name__ == "__main__":
    unittest.main()
