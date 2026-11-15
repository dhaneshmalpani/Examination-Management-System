import unittest
from datetime import date, timedelta

from werkzeug.security import generate_password_hash

import os, tempfile
os.environ.setdefault("DATABASE_URI", "sqlite:///" + os.path.join(tempfile.gettempdir(), "emp_test_isolated.db"))
from app import app, db
from models import (
    Booking,
    Course,
    Evaluation,
    Examination,
    ExaminationSlot,
    User,
)


class TestStudentSearchAndCancellation(unittest.TestCase):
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

            examiner = User(
                full_name="Examiner Alpha",
                email="ex_alpha@iitm.ac.in",
                password=generate_password_hash("Pass123"),
                role="examiner",
                approved=True,
                is_active=True,
                department="CS",
            )
            st1 = User(
                full_name="Student One",
                email="s1@study.iitm.ac.in",
                password=generate_password_hash("Pass123"),
                role="student",
                approved=True,
                is_active=True,
                roll_number="24F1001",
            )
            st2 = User(
                full_name="Student Two",
                email="s2@study.iitm.ac.in",
                password=generate_password_hash("Pass123"),
                role="student",
                approved=True,
                is_active=True,
                roll_number="24F1002",
            )
            db.session.add_all([examiner, st1, st2])
            db.session.flush()

            c1 = Course(course_code="CS2001", course_name="Software Engineering", status="active")
            c2 = Course(course_code="BSMA1001", course_name="Mathematics I", status="active")
            db.session.add_all([c1, c2])
            db.session.flush()

            exam_viva = Examination(
                course_id=c1.id,
                exam_name="Project Viva",
                exam_type="Viva",
                duration_minutes=20,
                max_marks=50,
                slot_creation_start=self.yesterday,
                slot_creation_end=self.next_week,
                slot_booking_start=self.yesterday,
                slot_booking_end=self.next_week,
                status="Booking Open",
                slot_creation_open=True,
                slot_booking_open=True,
            )
            exam_practical = Examination(
                course_id=c2.id,
                exam_name="Stats Lab Practical",
                exam_type="Practical",
                duration_minutes=45,
                max_marks=100,
                slot_creation_start=self.yesterday,
                slot_creation_end=self.next_week,
                slot_booking_start=self.yesterday,
                slot_booking_end=self.next_week,
                status="Booking Open",
                slot_creation_open=True,
                slot_booking_open=True,
            )
            exam_draft = Examination(
                course_id=c1.id,
                exam_name="Hidden Draft Exam",
                exam_type="Demo",
                duration_minutes=15,
                max_marks=25,
                slot_creation_start=self.tomorrow,
                slot_creation_end=self.next_week,
                slot_booking_start=self.tomorrow,
                slot_booking_end=self.next_week,
                status="Draft",
                slot_creation_open=False,
                slot_booking_open=False,
            )
            exam_past = Examination(
                course_id=c1.id,
                exam_name="Expired Window Exam",
                exam_type="Viva",
                duration_minutes=20,
                max_marks=50,
                slot_creation_start=self.yesterday,
                slot_creation_end=self.yesterday,
                slot_booking_start=self.yesterday,
                slot_booking_end=self.yesterday,
                status="Closed",
                slot_creation_open=False,
                slot_booking_open=False,
            )
            db.session.add_all([exam_viva, exam_practical, exam_draft, exam_past])
            db.session.flush()

            slot_a = ExaminationSlot(
                examination_id=exam_viva.id,
                examiner_id=examiner.id,
                slot_date=self.tomorrow,
                start_time="10:00",
                end_time="10:30",
                max_capacity=1,
                available_seats=1,
                status="Available",
            )
            slot_b = ExaminationSlot(
                examination_id=exam_viva.id,
                examiner_id=examiner.id,
                slot_date=self.tomorrow,
                start_time="11:00",
                end_time="11:30",
                max_capacity=2,
                available_seats=2,
                status="Available",
            )
            slot_past = ExaminationSlot(
                examination_id=exam_past.id,
                examiner_id=examiner.id,
                slot_date=self.yesterday,
                start_time="09:00",
                end_time="09:30",
                max_capacity=2,
                available_seats=1,
                status="Available",
            )
            slot_eval = ExaminationSlot(
                examination_id=exam_practical.id,
                examiner_id=examiner.id,
                slot_date=self.tomorrow,
                start_time="14:00",
                end_time="15:00",
                max_capacity=2,
                available_seats=1,
                status="Available",
            )
            db.session.add_all([slot_a, slot_b, slot_past, slot_eval])
            db.session.flush()

            past_booking = Booking(
                student_id=st1.id,
                slot_id=slot_past.id,
                examination_id=exam_past.id,
                status="Booked",
            )
            eval_booking = Booking(
                student_id=st1.id,
                slot_id=slot_eval.id,
                examination_id=exam_practical.id,
                status="Booked",
            )
            db.session.add_all([past_booking, eval_booking])
            db.session.flush()

            evaluation = Evaluation(
                booking_id=eval_booking.id,
                examiner_id=examiner.id,
                student_id=st1.id,
                examination_id=exam_practical.id,
                total_marks=80.0,
                remarks="Good work",
            )
            db.session.add(evaluation)
            db.session.commit()

            self.c1_id = c1.id
            self.c2_id = c2.id
            self.slot_a_id = slot_a.id
            self.slot_b_id = slot_b.id
            self.past_booking_id = past_booking.id
            self.eval_booking_id = eval_booking.id

    def tearDown(self):
        with app.app_context():
            db.session.remove()
            db.drop_all()

    def _login(self, email):
        self.client.get("/logout", follow_redirects=True)
        return self.client.post(
            "/login",
            data={"email": email, "password": "Pass123"},
            follow_redirects=True,
        )

    def test_student_search_and_filter_exams(self):
        """Student can browse, search by keyword, filter by course/type, and Draft exams stay hidden."""
        self._login("s1@study.iitm.ac.in")

        all_resp = self.client.get("/student/exams")
        self.assertEqual(all_resp.status_code, 200)
        self.assertIn(b"Project Viva", all_resp.data)
        self.assertIn(b"Stats Lab Practical", all_resp.data)
        self.assertNotIn(b"Hidden Draft Exam", all_resp.data)

        # Search by keyword q
        q_resp = self.client.get("/student/exams?q=Stats")
        self.assertIn(b"Stats Lab Practical", q_resp.data)
        self.assertNotIn(b"Project Viva", q_resp.data)

        # Filter by exam_type
        type_resp = self.client.get("/student/exams?exam_type=Viva")
        self.assertIn(b"Project Viva", type_resp.data)
        self.assertNotIn(b"Stats Lab Practical", type_resp.data)

        # Filter by course_id
        course_resp = self.client.get(f"/student/exams?course_id={self.c2_id}")
        self.assertIn(b"Stats Lab Practical", course_resp.data)
        self.assertNotIn(b"Project Viva", course_resp.data)

    def test_student_cancel_restores_capacity_and_allows_rebooking(self):
        """Cancelling a booking restores seat count, reopens a Full slot, and lets student book another slot."""
        self._login("s1@study.iitm.ac.in")

        # Book last seat of slot_a -> slot_a becomes Full (available_seats == 0)
        book_resp = self.client.post(f"/student/slots/{self.slot_a_id}/book", follow_redirects=True)
        self.assertIn(b"Slot booked successfully", book_resp.data)

        with app.app_context():
            slot_a = db.session.get(ExaminationSlot, self.slot_a_id)
            self.assertEqual(slot_a.available_seats, 0)
            self.assertEqual(slot_a.status, "Full")
            booking = Booking.query.filter_by(slot_id=self.slot_a_id, status="Booked").first()
            booking_id = booking.id

        # Another student cannot cancel s1's booking
        self._login("s2@study.iitm.ac.in")
        forbidden_cancel = self.client.post(f"/student/bookings/{booking_id}/cancel", follow_redirects=True)
        self.assertIn(b"do not have permission", forbidden_cancel.data)

        # Student 1 cancels the booking before deadline
        self._login("s1@study.iitm.ac.in")
        cancel_resp = self.client.post(f"/student/bookings/{booking_id}/cancel", follow_redirects=True)
        self.assertEqual(cancel_resp.status_code, 200)
        self.assertIn(b"Booking cancelled successfully", cancel_resp.data)

        with app.app_context():
            slot_a = db.session.get(ExaminationSlot, self.slot_a_id)
            cancelled_booking = db.session.get(Booking, booking_id)
            self.assertEqual(cancelled_booking.status, "Cancelled")
            self.assertEqual(slot_a.available_seats, 1)
            self.assertEqual(slot_a.status, "Available")

        # Re-cancelling an already cancelled booking is rejected
        repeat_cancel = self.client.post(f"/student/bookings/{booking_id}/cancel", follow_redirects=True)
        self.assertIn(b"Only active bookings can be cancelled", repeat_cancel.data)

        # Filtering booking history shows Cancelled status
        hist_resp = self.client.get("/student/bookings?status=Cancelled")
        self.assertIn(b"Project Viva", hist_resp.data)

        # Student 1 can now book slot_b for the same examination
        rebook_resp = self.client.post(f"/student/slots/{self.slot_b_id}/book", follow_redirects=True)
        self.assertIn(b"Slot booked successfully", rebook_resp.data)

    def test_cancellation_blocked_after_deadline_or_evaluation(self):
        """Cancellation is blocked once the deadline passes or if the booking is already evaluated."""
        self._login("s1@study.iitm.ac.in")

        past_resp = self.client.post(f"/student/bookings/{self.past_booking_id}/cancel", follow_redirects=True)
        self.assertIn(b"Cancellation deadline has passed", past_resp.data)

        eval_resp = self.client.post(f"/student/bookings/{self.eval_booking_id}/cancel", follow_redirects=True)
        self.assertIn(b"already been evaluated", eval_resp.data)


if __name__ == "__main__":
    unittest.main()
