from datetime import date, timedelta
from app import app, db
from models import (
    AuditLog,
    Booking,
    Course,
    ExamExaminer,
    Examination,
    ExaminationSlot,
    RubricCriterion,
    User,
)
from werkzeug.security import generate_password_hash

with app.app_context():
    today = date.today()
    cr_start = (today - timedelta(days=15)).strftime("%Y-%m-%d")
    cr_end = (today + timedelta(days=30)).strftime("%Y-%m-%d")
    bk_start = (today - timedelta(days=10)).strftime("%Y-%m-%d")
    bk_end = (today + timedelta(days=30)).strftime("%Y-%m-%d")
    s_date1 = (today + timedelta(days=1)).strftime("%Y-%m-%d")
    s_date2 = (today + timedelta(days=2)).strftime("%Y-%m-%d")
    s_date3 = (today + timedelta(days=3)).strftime("%Y-%m-%d")
    db.create_all()

    ex1 = User.query.filter_by(email="examiner1@iitm.ac.in").first()
    if not ex1:
        ex1 = User(
            full_name="Prof. K. Raman",
            email="examiner1@iitm.ac.in",
            password=generate_password_hash("Examiner@123"),
            role="examiner",
            approved=True,
            department="Computer Science",
            contact_details="Block A, Room 101",
        )
        db.session.add(ex1)

    ex2 = User.query.filter_by(email="examiner2@iitm.ac.in").first()
    if not ex2:
        ex2 = User(
            full_name="Prof. Ananya Rao",
            email="examiner2@iitm.ac.in",
            password=generate_password_hash("Examiner@123"),
            role="examiner",
            approved=True,
            department="Data Science",
            contact_details="Block C, Room 302",
        )
        db.session.add(ex2)

    ex_pending = User.query.filter_by(email="pending@iitm.ac.in").first()
    if not ex_pending:
        ex_pending = User(
            full_name="Dr. S. Sharma",
            email="pending@iitm.ac.in",
            password=generate_password_hash("Examiner@123"),
            role="examiner",
            approved=False,
            department="Mathematics",
            contact_details="Block B, Room 204",
        )
        db.session.add(ex_pending)

    stud = User.query.filter_by(email="student1@study.iitm.ac.in").first()
    if not stud:
        stud = User(
            full_name="Alice Johnson",
            email="student1@study.iitm.ac.in",
            password=generate_password_hash("Student@123"),
            role="student",
            approved=True,
            roll_number="24F3001001",
            department="BS in Data Science",
            contact_details="+91 9876543210",
        )
        db.session.add(stud)

    stud2 = User.query.filter_by(email="student2@study.iitm.ac.in").first()
    if not stud2:
        stud2 = User(
            full_name="Bob Smith",
            email="student2@study.iitm.ac.in",
            password=generate_password_hash("Student@123"),
            role="student",
            approved=True,
            roll_number="24F3001002",
            department="BS in Data Science",
            contact_details="+91 9876543211",
        )
        db.session.add(stud2)

    db.session.commit()

    course = Course.query.filter_by(course_code="CS2001").first()
    if not course:
        course = Course(
            course_code="CS2001",
            course_name="Modern Application Development I",
            description="Core full-stack web engineering with Flask and SQLite",
            status="active",
        )
        db.session.add(course)
        db.session.commit()

    exam = Examination.query.filter_by(exam_name="MAD-1 End-Term Viva").first()
    if not exam:
        exam = Examination(
            course_id=course.id,
            exam_name="MAD-1 End-Term Viva",
            exam_type="Viva",
            duration_minutes=20,
            max_marks=100.0,
            slot_creation_start=cr_start,
            slot_creation_end=cr_end,
            slot_booking_start=bk_start,
            slot_booking_end=bk_end,
            status="Booking Open",
            slot_creation_open=True,
            slot_booking_open=True,
            results_published=False,
        )
        db.session.add(exam)
        db.session.commit()

        db.session.add(ExamExaminer(examination_id=exam.id, examiner_id=ex1.id))
        db.session.add(ExamExaminer(examination_id=exam.id, examiner_id=ex2.id))

        rubric1 = RubricCriterion(examination_id=exam.id, criterion_name="Code & Architecture", max_marks=40, weightage=40, description="Working Flask routes and models")
        rubric2 = RubricCriterion(examination_id=exam.id, criterion_name="Viva & Understanding", max_marks=40, weightage=40, description="Explaining code logic")
        rubric3 = RubricCriterion(examination_id=exam.id, criterion_name="Database Design", max_marks=20, weightage=20, description="Understanding tables and relations")
        db.session.add_all([rubric1, rubric2, rubric3])
        db.session.commit()

        slot1 = ExaminationSlot(
            examination_id=exam.id,
            examiner_id=ex1.id,
            slot_date=s_date1,
            start_time="10:00",
            end_time="11:00",
            max_capacity=2,
            available_seats=1,
            status="Available",
        )
        slot2 = ExaminationSlot(
            examination_id=exam.id,
            examiner_id=ex1.id,
            slot_date=s_date2,
            start_time="11:30",
            end_time="12:30",
            max_capacity=2,
            available_seats=2,
            status="Available",
        )
        slot3 = ExaminationSlot(
            examination_id=exam.id,
            examiner_id=ex2.id,
            slot_date=s_date3,
            start_time="14:00",
            end_time="15:00",
            max_capacity=3,
            available_seats=3,
            status="Available",
        )
        db.session.add_all([slot1, slot2, slot3])
        db.session.commit()

        b1 = Booking(
            student_id=stud.id,
            slot_id=slot1.id,
            examination_id=exam.id,
            status="Booked",
        )
        db.session.add(b1)
        db.session.commit()

        admin_user = User.query.filter_by(role="admin").first()
        if admin_user:
            audit = AuditLog(
                action="System Initialized",
                entity_type="System",
                entity_id=1,
                performed_by_id=admin_user.id,
                details="Seeded initial courses, examiners, examination, slots, and rubrics for MAD-1",
                reason="Initial seed and bootstrap",
            )
            db.session.add(audit)
            db.session.commit()

    db.session.commit()
    print("Database seeded successfully with sample courses, exams, slots, rubrics, and test users!")
