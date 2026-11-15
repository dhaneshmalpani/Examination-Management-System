import os, tempfile
os.environ.setdefault("DATABASE_URI", "sqlite:///" + os.path.join(tempfile.gettempdir(), "emp_test_isolated.db"))

import unittest
from app import app, db
from models import User
from werkzeug.security import generate_password_hash

class TestExaminationPortalAuth(unittest.TestCase):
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
                db.session.commit()

    def tearDown(self):
        with app.app_context():
            db.session.remove()
            db.drop_all()

    def test_admin_preexistence_and_login(self):
        """Admin pre-exists and can log in."""
        with app.app_context():
            admin = User.query.filter_by(role="admin").first()
            self.assertIsNotNone(admin)
            self.assertEqual(admin.email, "admin@emp.iitm.ac.in")

        response = self.client.post("/login", data={
            "email": "admin@emp.iitm.ac.in",
            "password": "Admin@EMP2026",
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Administrator Dashboard", response.data)

    def test_student_registration_and_login(self):
        """Student can register and immediately log in."""
        reg_resp = self.client.post("/register", data={
            "full_name": "Gwen Stacy",
            "email": "gwen@study.iitm.ac.in",
            "password": "Password123",
            "role": "student",
            "department": "BS in Data Science",
            "roll_number": "24F3009999",
            "contact_details": "9876543210",
        }, follow_redirects=True)
        self.assertEqual(reg_resp.status_code, 200)
        self.assertIn(b"Registration successful", reg_resp.data)

        # Login
        login_resp = self.client.post("/login", data={
            "email": "gwen@study.iitm.ac.in",
            "password": "Password123",
        }, follow_redirects=True)
        self.assertEqual(login_resp.status_code, 200)
        self.assertIn(b"Student Portal", login_resp.data)

    def test_examiner_registration_needs_admin_approval(self):
        """Examiner can register, but cannot log in until approved by Admin."""
        reg_resp = self.client.post("/register", data={
            "full_name": "Dr. Sarah Connor",
            "email": "sarah@iitm.ac.in",
            "password": "FacultyPassword123",
            "role": "examiner",
            "department": "Computer Science",
            "roll_number": "",
            "contact_details": "Cabin 101",
        }, follow_redirects=True)
        self.assertEqual(reg_resp.status_code, 200)
        self.assertIn(b"once Admin approves", reg_resp.data)

        # Attempt login before approval -> MUST BE REJECTED
        pending_resp = self.client.post("/login", data={
            "email": "sarah@iitm.ac.in",
            "password": "FacultyPassword123",
        }, follow_redirects=True)
        self.assertIn(b"awaiting Admin approval", pending_resp.data)
        self.assertNotIn(b"Examiner Portal", pending_resp.data)

        # Admin approves examiner
        with app.app_context():
            examiner = User.query.filter_by(email="sarah@iitm.ac.in").first()
            examiner.approved = True
            db.session.commit()

        # Login after approval -> MUST SUCCEED
        approved_resp = self.client.post("/login", data={
            "email": "sarah@iitm.ac.in",
            "password": "FacultyPassword123",
        }, follow_redirects=True)
        self.assertIn(b"Examiner Portal", approved_resp.data)

    def test_role_access_restriction(self):
        """Users cannot access dashboards of other roles."""
        # Unauthenticated user visiting admin dashboard redirects to login
        resp = self.client.get("/admin/dashboard", follow_redirects=True)
        self.assertIn(b"Admin privileges required", resp.data)

    def test_admin_cannot_self_register(self):
        """Public users cannot register as Admin or any unauthorized role."""
        resp = self.client.post("/register", data={
            "full_name": "Hacker Admin",
            "email": "hacker@emp.iitm.ac.in",
            "password": "Password123",
            "role": "admin",
            "department": "Security",
        }, follow_redirects=True)
        self.assertIn(b"Invalid registration role", resp.data)

        with app.app_context():
            user = User.query.filter_by(email="hacker@emp.iitm.ac.in").first()
            self.assertIsNone(user)


if __name__ == "__main__":
    unittest.main()
