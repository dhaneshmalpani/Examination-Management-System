import unittest
from datetime import date, timedelta

from werkzeug.security import generate_password_hash

import os, tempfile
os.environ.setdefault("DATABASE_URI", "sqlite:///" + os.path.join(tempfile.gettempdir(), "emp_test_isolated.db"))
from app import app, db
from models import (
    AuditLog,
    Booking,
    Course,
    Evaluation,
    ExamExaminer,
    Examination,
    ExaminationSlot,
    User,
)


class TestReschedulingAndAudit(unittest.TestCase):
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
                full_name="Chief Administrator",
                email="admin@emp.iitm.ac.in",
                password=generate_password_hash("Admin@EMP2026"),
                role="admin",
                approved=True,
                is_active=True,
            )
            ex1 = User(
                full_name="Prof. One",
                email="ex1@iitm.ac.in",
                password=generate_password_hash("Pass123"),
                role="examiner",
                approved=True,
                is_active=True,
                department="CS",
            )
            ex2 = User(
                full_name="Prof. Two",
                email="ex2@iitm.ac.in",
                password=generate_password_hash("Pass123"),
                role="examiner",
                approved=True,
                is_active=True,
                department="EE",
            )
            st = User(
                full_name="Student Reschedule",
                email="st_resched@study.iitm.ac.in",
                password=generate_password_hash("Pass123"),
                role="student",
                approved=True,
                is_active=True,
                roll_number="24F9999",
            )
            db.session.add_all([admin, ex1, ex2, st])
            db.session.flush()

            course = Course(course_code="CS4001", course_name="Advanced Capstone", status="active")
            db.session.add(course)
            db.session.flush()

            exam = Examination(
                course_id=course.id,
                exam_name="Capstone Final Viva",
                exam_type="Viva",
                duration_minutes=30,
                max_marks=100.0,
                slot_creation_start=self.yesterday,
                slot_creation_end=self.next_week,
                slot_booking_start=self.yesterday,
                slot_booking_end=self.next_week,
                status="Booking Open",
                slot_creation_open=True,
                slot_booking_open=True,
            )
            db.session.add(exam)
            db.session.flush()

            db.session.add(ExamExaminer(examination_id=exam.id, examiner_id=ex1.id))
            db.session.flush()

            # Slot 1: currently holds booking (capacity 1, available 0 -> Full)
            slot1 = ExaminationSlot(
                examination_id=exam.id,
                examiner_id=ex1.id,
                slot_date=self.tomorrow,
                start_time="09:00",
                end_time="10:00",
                max_capacity=1,
                available_seats=0,
                status="Full",
            )
            # Slot 2: target destination (capacity 1, available 1 -> Available)
            slot2 = ExaminationSlot(
                examination_id=exam.id,
                examiner_id=ex1.id,
                slot_date=self.tomorrow,
                start_time="11:00",
                end_time="12:00",
                max_capacity=1,
                available_seats=1,
                status="Available",
            )
            db.session.add_all([slot1, slot2])
            db.session.flush()

            booking = Booking(
                student_id=st.id,
                slot_id=slot1.id,
                examination_id=exam.id,
                status="Booked",
            )
            db.session.add(booking)
            db.session.commit()

            self.admin_id = admin.id
            self.ex1_id = ex1.id
            self.ex2_id = ex2.id
            self.slot1_id = slot1.id
            self.slot2_id = slot2.id
            self.booking_id = booking.id
            self.exam_id = exam.id

    def tearDown(self):
        with app.app_context():
            db.session.remove()
            db.drop_all()

    def _login(self, email="admin@emp.iitm.ac.in", password="Admin@EMP2026"):
        self.client.get("/logout", follow_redirects=True)
        return self.client.post(
            "/login",
            data={"email": email, "password": password},
            follow_redirects=True,
        )

    def test_admin_reschedule_booking_capacity_and_audit(self):
        """Admin can reschedule booking; slot capacities update atomically and audit log is recorded."""
        self._login()

        # Reschedule booking from slot1 to slot2
        res = self.client.post(
            f"/admin/bookings/{self.booking_id}/reschedule",
            data={
                "new_slot_id": str(self.slot2_id),
                "reason": "Student requested slot change due to timetable conflict",
            },
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"rescheduled successfully", res.data)

        with app.app_context():
            b = db.session.get(Booking, self.booking_id)
            s1 = db.session.get(ExaminationSlot, self.slot1_id)
            s2 = db.session.get(ExaminationSlot, self.slot2_id)

            # Booking now points to slot2
            self.assertEqual(b.slot_id, self.slot2_id)

            # Old slot1 has restored seat and flipped back to Available
            self.assertEqual(s1.available_seats, 1)
            self.assertEqual(s1.status, "Available")

            # Target slot2 has consumed seat and flipped to Full
            self.assertEqual(s2.available_seats, 0)
            self.assertEqual(s2.status, "Full")

            # Verify audit log entry
            log = AuditLog.query.filter_by(action="Reschedule Booking", entity_id=self.booking_id).first()
            self.assertIsNotNone(log)
            self.assertIn("timetable conflict", log.reason)
            self.assertIn("Student Reschedule", log.details)

    def test_admin_reassign_examiner_and_audit(self):
        """Admin can reassign an examiner on a slot, assigning exam permissions and recording audit log."""
        self._login()

        res = self.client.post(
            f"/admin/slots/{self.slot1_id}/reassign",
            data={
                "examiner_id": str(self.ex2_id),
                "reason": "Prof. One on emergency medical leave",
            },
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"reassigned successfully", res.data)

        with app.app_context():
            s1 = db.session.get(ExaminationSlot, self.slot1_id)
            self.assertEqual(s1.examiner_id, self.ex2_id)

            # Verify new examiner has ExamExaminer association
            assigned = ExamExaminer.query.filter_by(examination_id=self.exam_id, examiner_id=self.ex2_id).first()
            self.assertIsNotNone(assigned)

            # Verify audit log
            log = AuditLog.query.filter_by(action="Reassign Examiner", entity_id=self.slot1_id).first()
            self.assertIsNotNone(log)
            self.assertIn("medical leave", log.reason)
            self.assertIn("Prof. Two", log.details)

    def test_admin_cancel_booking_and_audit_log_filters(self):
        """Admin cancellation restores capacity and creates audit log, filterable on audit log view."""
        self._login()

        # Admin cancels booking
        res = self.client.post(
            f"/admin/bookings/{self.booking_id}/cancel",
            data={"reason": "Admin cancellation per student request"},
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"cancelled by Admin", res.data)

        with app.app_context():
            b = db.session.get(Booking, self.booking_id)
            s1 = db.session.get(ExaminationSlot, self.slot1_id)
            self.assertEqual(b.status, "Cancelled")
            self.assertEqual(s1.available_seats, 1)
            self.assertEqual(s1.status, "Available")

        # Test Audit Logs page with search and action filters
        audit_page = self.client.get("/admin/audit_logs")
        self.assertEqual(audit_page.status_code, 200)
        self.assertIn(b"Admin Cancel Booking", audit_page.data)
        self.assertIn(b"per student request", audit_page.data)

        # Filter by action
        filtered = self.client.get("/admin/audit_logs?action=Admin+Cancel+Booking")
        self.assertIn(b"Admin Cancel Booking", filtered.data)

        # Search by query
        searched = self.client.get("/admin/audit_logs?q=student+request")
        self.assertIn(b"Admin Cancel Booking", searched.data)


if __name__ == "__main__":
    unittest.main()
