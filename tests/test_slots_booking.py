import threading
import unittest
from datetime import date, timedelta

from werkzeug.security import generate_password_hash

import os, tempfile
os.environ.setdefault("DATABASE_URI", "sqlite:///" + os.path.join(tempfile.gettempdir(), "emp_test_isolated.db"))
from app import app, db
from models import (
    Booking,
    Course,
    ExamExaminer,
    Examination,
    ExaminationSlot,
    User,
)


class TestSlotsAndBooking(unittest.TestCase):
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
                    "ON bookings (student_id, examination_id) WHERE status = 'Booked'"
                )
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
            db.session.add_all([ex1, ex2, st1, st2])
            db.session.flush()

            course = Course(
                course_code="CS2001",
                course_name="Software Engineering",
                status="active",
            )
            db.session.add(course)
            db.session.flush()

            # Exam 1: slot creation open, booking not started yet (editable slots)
            exam_pre_booking = Examination(
                course_id=course.id,
                exam_name="Viva Pre-Booking",
                exam_type="Viva",
                duration_minutes=30,
                max_marks=50,
                slot_creation_start=self.yesterday,
                slot_creation_end=self.tomorrow,
                slot_booking_start=self.tomorrow,
                slot_booking_end=self.next_week,
                status="Slot Creation",
                slot_creation_open=True,
                slot_booking_open=False,
            )
            # Exam 2: booking open
            exam_booking_open = Examination(
                course_id=course.id,
                exam_name="Viva Booking Open",
                exam_type="Viva",
                duration_minutes=30,
                max_marks=50,
                slot_creation_start=self.yesterday,
                slot_creation_end=self.next_week,
                slot_booking_start=self.yesterday,
                slot_booking_end=self.next_week,
                status="Booking Open",
                slot_creation_open=True,
                slot_booking_open=True,
            )
            # Exam 3: slot creation closed
            exam_creation_closed = Examination(
                course_id=course.id,
                exam_name="Viva Creation Closed",
                exam_type="Viva",
                duration_minutes=30,
                max_marks=50,
                slot_creation_start=self.yesterday,
                slot_creation_end=self.yesterday,
                slot_booking_start=self.tomorrow,
                slot_booking_end=self.next_week,
                status="Closed",
                slot_creation_open=False,
                slot_booking_open=False,
            )
            db.session.add_all([exam_pre_booking, exam_booking_open, exam_creation_closed])
            db.session.flush()

            # Assign ex1 to all 3 exams; ex2 is NOT assigned
            for exm in (exam_pre_booking, exam_booking_open, exam_creation_closed):
                db.session.add(ExamExaminer(examination_id=exm.id, examiner_id=ex1.id))
            db.session.commit()

            self.ex1_id = ex1.id
            self.ex2_id = ex2.id
            self.st1_id = st1.id
            self.st2_id = st2.id
            self.exam_pre_id = exam_pre_booking.id
            self.exam_open_id = exam_booking_open.id
            self.exam_closed_id = exam_creation_closed.id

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

    def test_examiner_slot_creation_and_validation(self):
        """Assigned examiner can create slot during open window; invalid inputs and unassigned/closed exams are rejected."""
        self._login("ex1@iitm.ac.in")

        # Invalid time range (end <= start)
        bad_time = self.client.post(
            f"/examiner/exams/{self.exam_pre_id}/slots/add",
            data={
                "slot_date": self.tomorrow,
                "start_time": "11:00",
                "end_time": "10:00",
                "max_capacity": "3",
            },
            follow_redirects=True,
        )
        self.assertIn(b"End time must be after start time", bad_time.data)

        # Invalid capacity (< 1)
        bad_cap = self.client.post(
            f"/examiner/exams/{self.exam_pre_id}/slots/add",
            data={
                "slot_date": self.tomorrow,
                "start_time": "10:00",
                "end_time": "11:00",
                "max_capacity": "0",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Maximum student capacity must be at least 1", bad_cap.data)

        # Valid creation
        ok = self.client.post(
            f"/examiner/exams/{self.exam_pre_id}/slots/add",
            data={
                "slot_date": self.tomorrow,
                "start_time": "10:00",
                "end_time": "11:00",
                "max_capacity": "4",
            },
            follow_redirects=True,
        )
        self.assertEqual(ok.status_code, 200)
        self.assertIn(b"Examination slot created successfully", ok.data)

        # Closed creation window rejected
        closed = self.client.post(
            f"/examiner/exams/{self.exam_closed_id}/slots/add",
            data={
                "slot_date": self.tomorrow,
                "start_time": "10:00",
                "end_time": "11:00",
                "max_capacity": "2",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Slot creation is currently closed", closed.data)

        # Unassigned examiner rejected
        self._login("ex2@iitm.ac.in")
        unassigned = self.client.post(
            f"/examiner/exams/{self.exam_pre_id}/slots/add",
            data={
                "slot_date": self.tomorrow,
                "start_time": "12:00",
                "end_time": "13:00",
                "max_capacity": "2",
            },
            follow_redirects=True,
        )
        self.assertIn(b"not assigned to this examination", unassigned.data)

    def test_examiner_edit_and_delete_slot_rules(self):
        """Examiner can edit/delete own slot before booking starts; blocked after booking starts or by another examiner."""
        with app.app_context():
            pre_slot = ExaminationSlot(
                examination_id=self.exam_pre_id,
                examiner_id=self.ex1_id,
                slot_date=self.tomorrow,
                start_time="09:00",
                end_time="10:00",
                max_capacity=3,
                available_seats=3,
                status="Available",
            )
            open_slot = ExaminationSlot(
                examination_id=self.exam_open_id,
                examiner_id=self.ex1_id,
                slot_date=self.tomorrow,
                start_time="14:00",
                end_time="15:00",
                max_capacity=2,
                available_seats=2,
                status="Available",
            )
            db.session.add_all([pre_slot, open_slot])
            db.session.commit()
            pre_slot_id = pre_slot.id
            open_slot_id = open_slot.id

        # Another examiner cannot edit or delete
        self._login("ex2@iitm.ac.in")
        other_edit = self.client.post(
            f"/examiner/slots/edit/{pre_slot_id}",
            data={
                "slot_date": self.tomorrow,
                "start_time": "09:30",
                "end_time": "10:30",
                "max_capacity": "5",
            },
            follow_redirects=True,
        )
        self.assertIn(b"do not have permission", other_edit.data)

        other_del = self.client.post(
            f"/examiner/slots/delete/{pre_slot_id}",
            follow_redirects=True,
        )
        self.assertIn(b"do not have permission", other_del.data)

        # Owner can edit before booking starts
        self._login("ex1@iitm.ac.in")
        edit_ok = self.client.post(
            f"/examiner/slots/edit/{pre_slot_id}",
            data={
                "slot_date": self.tomorrow,
                "start_time": "09:30",
                "end_time": "10:30",
                "max_capacity": "5",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Slot updated successfully", edit_ok.data)

        # Owner cannot edit/delete after booking starts
        edit_locked = self.client.post(
            f"/examiner/slots/edit/{open_slot_id}",
            data={
                "slot_date": self.tomorrow,
                "start_time": "15:00",
                "end_time": "16:00",
                "max_capacity": "4",
            },
            follow_redirects=True,
        )
        self.assertIn(b"cannot be updated after student booking starts", edit_locked.data)

        del_locked = self.client.post(
            f"/examiner/slots/delete/{open_slot_id}",
            follow_redirects=True,
        )
        self.assertIn(b"cannot be removed after student booking starts", del_locked.data)

        # Owner can delete pre-booking slot
        del_ok = self.client.post(
            f"/examiner/slots/delete/{pre_slot_id}",
            follow_redirects=True,
        )
        self.assertIn(b"Examination slot removed", del_ok.data)

    def test_student_booking_flow_full_and_duplicate_prevention(self):
        """Student booking decrements seats atomically, marks Full at 0, and blocks duplicates/closed exams."""
        with app.app_context():
            slot1 = ExaminationSlot(
                examination_id=self.exam_open_id,
                examiner_id=self.ex1_id,
                slot_date=self.tomorrow,
                start_time="10:00",
                end_time="11:00",
                max_capacity=1,
                available_seats=1,
                status="Available",
            )
            slot2 = ExaminationSlot(
                examination_id=self.exam_open_id,
                examiner_id=self.ex1_id,
                slot_date=self.tomorrow,
                start_time="11:30",
                end_time="12:30",
                max_capacity=2,
                available_seats=2,
                status="Available",
            )
            closed_slot = ExaminationSlot(
                examination_id=self.exam_pre_id,
                examiner_id=self.ex1_id,
                slot_date=self.tomorrow,
                start_time="13:00",
                end_time="14:00",
                max_capacity=2,
                available_seats=2,
                status="Available",
            )
            db.session.add_all([slot1, slot2, closed_slot])
            db.session.commit()
            s1_id, s2_id, closed_s_id = slot1.id, slot2.id, closed_slot.id

        # Student 1 books slot1 (capacity=1 -> becomes Full)
        self._login("st1@study.iitm.ac.in")
        resp1 = self.client.post(f"/student/slots/{s1_id}/book", follow_redirects=True)
        self.assertEqual(resp1.status_code, 200)
        self.assertIn(b"Slot booked successfully", resp1.data)

        with app.app_context():
            refreshed = db.session.get(ExaminationSlot, s1_id)
            self.assertEqual(refreshed.available_seats, 0)
            self.assertEqual(refreshed.status, "Full")

        # Student 1 tries to book slot2 for same exam -> rejected as duplicate
        dup = self.client.post(f"/student/slots/{s2_id}/book", follow_redirects=True)
        self.assertIn(b"already have an active booking", dup.data)

        # Student 1 tries to book slot on closed exam -> rejected
        closed_resp = self.client.post(f"/student/slots/{closed_s_id}/book", follow_redirects=True)
        self.assertIn(b"booking is currently closed", closed_resp.data)

        # Student 2 tries to book full slot1 -> rejected
        self._login("st2@study.iitm.ac.in")
        full_resp = self.client.post(f"/student/slots/{s1_id}/book", follow_redirects=True)
        self.assertIn(b"already full or unavailable", full_resp.data)

    def test_last_seat_concurrency(self):
        """Two concurrent requests for the last remaining seat allow only 1 booking and never overbook."""
        with app.app_context():
            last_seat_slot = ExaminationSlot(
                examination_id=self.exam_open_id,
                examiner_id=self.ex1_id,
                slot_date=self.tomorrow,
                start_time="16:00",
                end_time="17:00",
                max_capacity=1,
                available_seats=1,
                status="Available",
            )
            db.session.add(last_seat_slot)
            db.session.commit()
            slot_id = last_seat_slot.id

        results = []
        barrier = threading.Barrier(2)

        def book_as(email):
            client = app.test_client()
            client.post("/login", data={"email": email, "password": "Pass123"})
            barrier.wait()
            resp = client.post(f"/student/slots/{slot_id}/book", follow_redirects=True)
            results.append(resp.data)

        t1 = threading.Thread(target=book_as, args=("st1@study.iitm.ac.in",))
        t2 = threading.Thread(target=book_as, args=("st2@study.iitm.ac.in",))
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        successes = sum(1 for body in results if b"Slot booked successfully" in body)
        self.assertEqual(successes, 1)

        with app.app_context():
            slot = db.session.get(ExaminationSlot, slot_id)
            bookings_count = Booking.query.filter_by(slot_id=slot_id, status="Booked").count()
            self.assertEqual(slot.available_seats, 0)
            self.assertEqual(slot.status, "Full")
            self.assertEqual(bookings_count, 1)


if __name__ == "__main__":
    unittest.main()
