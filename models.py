from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()

class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="student")
    approved = db.Column(db.Boolean, default=True)
    is_active = db.Column(db.Boolean, default=True)
    roll_number = db.Column(db.String(50), nullable=True)
    department = db.Column(db.String(100), nullable=True)
    contact_details = db.Column(db.String(200), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.now)

    def __repr__(self):
        return f"<User {self.full_name} ({self.role})>"


class Course(db.Model):
    __tablename__ = "courses"
    id = db.Column(db.Integer, primary_key=True)
    course_code = db.Column(db.String(20), unique=True, nullable=False)
    course_name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(20), default="active")
    created_at = db.Column(db.DateTime, default=datetime.now)

    examinations = db.relationship("Examination", backref="course", cascade="all, delete-orphan", lazy=True)

    def __repr__(self):
        return f"<Course {self.course_code}>"


class Examination(db.Model):
    __tablename__ = "examinations"
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey("courses.id"), nullable=False)
    exam_name = db.Column(db.String(120), nullable=False)
    exam_type = db.Column(db.String(50), default="Viva")
    duration_minutes = db.Column(db.Integer, default=20)
    max_marks = db.Column(db.Float, default=100.0)
    slot_creation_start = db.Column(db.String(20), nullable=False)
    slot_creation_end = db.Column(db.String(20), nullable=False)
    slot_booking_start = db.Column(db.String(20), nullable=False)
    slot_booking_end = db.Column(db.String(20), nullable=False)
    status = db.Column(db.String(30), default="Draft")
    slot_creation_open = db.Column(db.Boolean, default=True)
    slot_booking_open = db.Column(db.Boolean, default=True)
    results_published = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.now)

    rubrics = db.relationship("RubricCriterion", backref="examination", cascade="all, delete-orphan", lazy=True)
    slots = db.relationship("ExaminationSlot", backref="examination", cascade="all, delete-orphan", lazy=True)
    bookings = db.relationship("Booking", backref="examination", lazy=True)

    def __repr__(self):
        return f"<Examination {self.exam_name}>"


class ExamExaminer(db.Model):
    __tablename__ = "exam_examiners"
    id = db.Column(db.Integer, primary_key=True)
    examination_id = db.Column(db.Integer, db.ForeignKey("examinations.id"), nullable=False)
    examiner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)

    examination = db.relationship("Examination", backref="assigned_examiners", lazy=True)
    examiner = db.relationship("User", backref="assigned_exams", lazy=True)


class RubricCriterion(db.Model):
    __tablename__ = "rubric_criteria"
    id = db.Column(db.Integer, primary_key=True)
    examination_id = db.Column(db.Integer, db.ForeignKey("examinations.id"), nullable=False)
    criterion_name = db.Column(db.String(100), nullable=False)
    max_marks = db.Column(db.Float, nullable=False)
    weightage = db.Column(db.Float, nullable=False)
    description = db.Column(db.Text, nullable=True)

    def __repr__(self):
        return f"<Rubric {self.criterion_name} ({self.max_marks} marks)>"


class ExaminationSlot(db.Model):
    __tablename__ = "examination_slots"
    id = db.Column(db.Integer, primary_key=True)
    examination_id = db.Column(db.Integer, db.ForeignKey("examinations.id"), nullable=False)
    examiner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    slot_date = db.Column(db.String(20), nullable=False)
    start_time = db.Column(db.String(10), nullable=False)
    end_time = db.Column(db.String(10), nullable=False)
    max_capacity = db.Column(db.Integer, default=1, nullable=False)
    available_seats = db.Column(db.Integer, default=1, nullable=False)
    status = db.Column(db.String(20), default="Available")

    examiner = db.relationship("User", backref="created_slots", lazy=True)
    bookings = db.relationship("Booking", backref="slot", lazy=True)

    def __repr__(self):
        return f"<Slot {self.slot_date} {self.start_time}-{self.end_time}>"


class Booking(db.Model):
    __tablename__ = "bookings"
    __table_args__ = (
        db.Index(
            "uq_active_student_exam_booking",
            "student_id",
            "examination_id",
            unique=True,
            sqlite_where=db.text("status = 'Booked'"),
        ),
    )
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    slot_id = db.Column(db.Integer, db.ForeignKey("examination_slots.id"), nullable=False)
    examination_id = db.Column(db.Integer, db.ForeignKey("examinations.id"), nullable=False)
    booking_date = db.Column(db.DateTime, default=datetime.now)
    status = db.Column(db.String(20), default="Booked")

    student = db.relationship("User", backref="bookings", lazy=True)

    def __repr__(self):
        return f"<Booking Student:{self.student_id} Exam:{self.examination_id} ({self.status})>"


class Evaluation(db.Model):
    __tablename__ = "evaluations"
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id"), nullable=False, unique=True)
    examination_id = db.Column(db.Integer, db.ForeignKey("examinations.id"), nullable=False)
    examiner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    total_marks = db.Column(db.Float, nullable=False)
    remarks = db.Column(db.Text, nullable=True)
    evaluated_at = db.Column(db.DateTime, default=datetime.now)

    booking = db.relationship("Booking", backref=db.backref("evaluation", uselist=False), lazy=True)
    examination = db.relationship("Examination", backref="evaluations", lazy=True)
    examiner = db.relationship("User", foreign_keys=[examiner_id], backref="evaluations_given", lazy=True)
    student = db.relationship("User", foreign_keys=[student_id], backref="evaluations_received", lazy=True)
    scores = db.relationship("CriterionScore", backref="evaluation", cascade="all, delete-orphan", lazy=True)


class CriterionScore(db.Model):
    __tablename__ = "criterion_scores"
    id = db.Column(db.Integer, primary_key=True)
    evaluation_id = db.Column(db.Integer, db.ForeignKey("evaluations.id"), nullable=False)
    criterion_id = db.Column(db.Integer, db.ForeignKey("rubric_criteria.id"), nullable=False)
    marks_obtained = db.Column(db.Float, nullable=False)

    criterion = db.relationship("RubricCriterion", backref="criterion_scores", lazy=True)


class AuditLog(db.Model):
    __tablename__ = "audit_logs"
    id = db.Column(db.Integer, primary_key=True)
    action = db.Column(db.String(50), nullable=False)
    entity_type = db.Column(db.String(50), nullable=False)
    entity_id = db.Column(db.Integer, nullable=False)
    performed_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    details = db.Column(db.Text, nullable=False)
    reason = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.now)

    performer = db.relationship("User", backref="audit_logs_created", lazy=True)

    def __repr__(self):
        return f"<AuditLog {self.action} on {self.entity_type}:{self.entity_id}>"
