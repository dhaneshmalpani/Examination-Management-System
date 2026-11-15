import os
import sys
from datetime import datetime

from flask import Flask, flash, redirect, render_template, request, session, url_for
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config
from models import (
    AuditLog,
    Booking,
    Course,
    CriterionScore,
    Evaluation,
    ExamExaminer,
    Examination,
    ExaminationSlot,
    RubricCriterion,
    User,
    db,
)

app = Flask(__name__)
app.config.from_object(Config)

os.makedirs(os.path.join(app.root_path, "instance"), exist_ok=True)

db.init_app(app)


# Helpers
def get_current_user():
    if "user_id" not in session:
        return None
    user = db.session.get(User, session["user_id"])
    if not user or not user.is_active:
        session.clear()
        return None
    if user.role == "examiner" and not user.approved:
        session.clear()
        return None
    return user


@app.context_processor
def inject_user():
    user = get_current_user()
    return dict(current_user=user)



def today():
    return datetime.now().strftime("%Y-%m-%d")


def slot_creation_allowed(exam):
    t = today()
    return (
        exam.slot_creation_open
        and exam.status in ("Slot Creation", "Booking Open")
        and exam.slot_creation_start <= t <= exam.slot_creation_end
    )


def booking_before_start(exam):
    return today() < exam.slot_booking_start


def booking_allowed(exam):
    t = today()
    return (
        exam.slot_booking_open
        and exam.status == "Booking Open"
        and exam.slot_booking_start <= t <= exam.slot_booking_end
    )


def cancellation_allowed(booking):
    if not booking or booking.status != "Booked" or booking.evaluation is not None:
        return False
    t = today()
    return t <= booking.examination.slot_booking_end and t <= booking.slot.slot_date



# Auth routes
@app.route("/")
def index():
    if "user_id" in session:
        role = session.get("role")
        if role == "admin":
            return redirect(url_for("admin_dashboard"))
        elif role == "examiner":
            return redirect(url_for("examiner_dashboard"))
        elif role == "student":
            return redirect(url_for("student_dashboard"))
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if "user_id" in session:
        return redirect(url_for("index"))

    if request.method == "POST":
        full_name  = request.form.get("full_name", "").strip()
        email      = request.form.get("email", "").strip().lower()
        password   = request.form.get("password", "")
        role       = request.form.get("role", "student")
        department = request.form.get("department", "").strip()
        roll_number = request.form.get("roll_number", "").strip().upper()
        contact    = request.form.get("contact_details", "").strip()

        if role not in ("student", "examiner"):
            flash("Invalid registration role. Only students and examiners can register.", "danger")
            return render_template("register.html")

        if not full_name or not email or not password or not department:
            flash("Please fill in all required fields.", "danger")
            return render_template("register.html")

        if len(password) < 6:
            flash("Password must be at least 6 characters.", "danger")
            return render_template("register.html")

        if User.query.filter_by(email=email).first():
            flash("An account with this email already exists.", "danger")
            return render_template("register.html")

        if role == "student" and roll_number:
            if User.query.filter_by(roll_number=roll_number).first():
                flash("A student with this roll number already exists.", "danger")
                return render_template("register.html")

        approved = True if role == "student" else False

        new_user = User(
            full_name=full_name,
            email=email,
            password=generate_password_hash(password),
            role=role,
            approved=approved,
            is_active=True,
            department=department,
            roll_number=roll_number if role == "student" else None,
            contact_details=contact,
        )
        db.session.add(new_user)
        db.session.commit()

        if role == "examiner":
            flash("Registration submitted! You can log in once Admin approves your account.", "info")
        else:
            flash("Registration successful! Please log in.", "success")

        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("index"))

    if request.method == "POST":
        email    = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()

        if user and check_password_hash(user.password, password):
            if not user.is_active:
                flash("Your account has been deactivated. Please contact the administrator.", "danger")
                return redirect(url_for("login"))

            if user.role == "examiner" and not user.approved:
                flash("Your account is awaiting Admin approval. You may log in once approved.", "warning")
                return redirect(url_for("login"))

            session["user_id"]   = user.id
            session["role"]      = user.role
            session["full_name"] = user.full_name

            flash(f"Welcome back, {user.full_name}!", "success")

            if user.role == "admin":
                return redirect(url_for("admin_dashboard"))
            elif user.role == "examiner":
                return redirect(url_for("examiner_dashboard"))
            else:
                return redirect(url_for("student_dashboard"))

        flash("Invalid email or password.", "danger")
        return redirect(url_for("login"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out successfully.", "info")
    return redirect(url_for("login"))


@app.route("/profile", methods=["GET", "POST"])
def profile():
    if "user_id" not in session:
        return redirect(url_for("login"))
    user = db.session.get(User, session["user_id"])
    if request.method == "POST":
        user.full_name       = request.form.get("full_name", user.full_name).strip()
        user.department      = request.form.get("department", user.department or "").strip()
        user.contact_details = request.form.get("contact_details", user.contact_details or "").strip()
        db.session.commit()
        session["full_name"] = user.full_name
        flash("Profile updated!", "success")
        return redirect(url_for("profile"))
    return render_template("profile.html", user=user)



# Admin routes
@app.route("/admin/dashboard")
def admin_dashboard():
    user = get_current_user()
    if not user or user.role != "admin":
        flash("Access denied. Admin privileges required.", "danger")
        return redirect(url_for("login"))

    metrics = {
        "courses":          Course.query.count(),
        "examinations":     Examination.query.count(),
        "examiners":        User.query.filter_by(role="examiner").count(),
        "students":         User.query.filter_by(role="student").count(),
        "slots":            ExaminationSlot.query.count(),
        "bookings":         Booking.query.count(),
        "pending_examiners": User.query.filter_by(role="examiner", approved=False).count(),
    }

    recent_exams  = Examination.query.order_by(Examination.id.desc()).limit(5).all()
    pending_list  = User.query.filter_by(role="examiner", approved=False).all()

    return render_template(
        "admin_dashboard.html",
        metrics=metrics,
        recent_exams=recent_exams,
        pending_list=pending_list,
    )



@app.route("/admin/courses")
def admin_courses():
    if "user_id" not in session or session.get("role") != "admin":
        flash("Admin privileges required.", "danger")
        return redirect(url_for("login"))

    search_query = request.args.get("q", "").strip()
    if search_query:
        courses = Course.query.filter(
            (Course.course_code.ilike(f"%{search_query}%")) |
            (Course.course_name.ilike(f"%{search_query}%"))
        ).all()
    else:
        courses = Course.query.order_by(Course.created_at.desc()).all()

    return render_template("admin_courses.html", courses=courses, search_query=search_query)


@app.route("/admin/courses/add", methods=["GET", "POST"])
def admin_add_course():
    if "user_id" not in session or session.get("role") != "admin":
        flash("Admin privileges required.", "danger")
        return redirect(url_for("login"))

    if request.method == "POST":
        course_code = request.form.get("course_code", "").strip().upper()
        course_name = request.form.get("course_name", "").strip()
        description = request.form.get("description", "").strip()
        status      = request.form.get("status", "active")

        if not course_code or not course_name:
            flash("Course Code and Course Name are required.", "danger")
            return render_template("admin_course_form.html", action="Add")

        if Course.query.filter_by(course_code=course_code).first():
            flash(f"Course code '{course_code}' already exists.", "danger")
            return render_template("admin_course_form.html", action="Add")

        course = Course(course_code=course_code, course_name=course_name,
                        description=description, status=status)
        db.session.add(course)
        db.session.commit()
        flash(f"Course '{course_code}' added successfully!", "success")
        return redirect(url_for("admin_courses"))

    return render_template("admin_course_form.html", action="Add", course=None)


@app.route("/admin/courses/edit/<int:course_id>", methods=["GET", "POST"])
def admin_edit_course(course_id):
    if "user_id" not in session or session.get("role") != "admin":
        flash("Admin privileges required.", "danger")
        return redirect(url_for("login"))

    course = db.session.get(Course, course_id)
    if not course:
        flash("Course not found.", "danger")
        return redirect(url_for("admin_courses"))

    if request.method == "POST":
        course_name = request.form.get("course_name", "").strip()
        if not course_name:
            flash("Course Name is required.", "danger")
            return render_template("admin_course_form.html", action="Edit", course=course)

        course.course_name  = course_name
        course.description  = request.form.get("description", "").strip()
        course.status       = request.form.get("status", "active")
        db.session.commit()
        flash("Course updated successfully!", "success")
        return redirect(url_for("admin_courses"))

    return render_template("admin_course_form.html", action="Edit", course=course)


@app.route("/admin/courses/delete/<int:course_id>", methods=["POST"])
def admin_delete_course(course_id):
    if "user_id" not in session or session.get("role") != "admin":
        flash("Admin privileges required.", "danger")
        return redirect(url_for("login"))

    course = db.session.get(Course, course_id)
    if not course:
        flash("Course not found.", "danger")
        return redirect(url_for("admin_courses"))

    if course.examinations:
        flash(f"Cannot delete '{course.course_code}' — it has linked examinations. Remove them first.", "danger")
        return redirect(url_for("admin_courses"))

    db.session.delete(course)
    db.session.commit()
    flash("Course deleted successfully.", "info")
    return redirect(url_for("admin_courses"))



@app.route("/admin/examinations")
def admin_examinations():
    if "user_id" not in session or session.get("role") != "admin":
        flash("Admin privileges required.", "danger")
        return redirect(url_for("login"))

    search_query = request.args.get("q", "").strip()
    if search_query:
        exams = Examination.query.filter(
            (Examination.exam_name.ilike(f"%{search_query}%")) |
            (Examination.exam_type.ilike(f"%{search_query}%"))
        ).all()
    else:
        exams = Examination.query.order_by(Examination.created_at.desc()).all()

    return render_template("admin_examinations.html", exams=exams, search_query=search_query)


@app.route("/admin/examinations/add", methods=["GET", "POST"])
def admin_add_examination():
    if "user_id" not in session or session.get("role") != "admin":
        flash("Admin privileges required.", "danger")
        return redirect(url_for("login"))

    courses = Course.query.filter_by(status="active").all()
    if not courses:
        flash("Please create at least one active course before creating an examination.", "warning")
        return redirect(url_for("admin_add_course"))

    if request.method == "POST":
        course_id    = request.form.get("course_id")
        exam_name    = request.form.get("exam_name", "").strip()
        exam_type    = request.form.get("exam_type", "Viva")
        duration     = request.form.get("duration_minutes", 20)
        max_marks    = request.form.get("max_marks", 100.0)
        cr_start     = request.form.get("slot_creation_start", "").strip()
        cr_end       = request.form.get("slot_creation_end", "").strip()
        bk_start     = request.form.get("slot_booking_start", "").strip()
        bk_end       = request.form.get("slot_booking_end", "").strip()
        status       = request.form.get("status", "Draft")

        if not exam_name or not cr_start or not cr_end or not bk_start or not bk_end:
            flash("All fields including timeline dates are required.", "danger")
            return render_template("admin_examination_form.html", action="Add", courses=courses, exam=None)

        try:
            duration  = int(duration)
            max_marks = float(max_marks)
        except ValueError:
            flash("Duration and Maximum Marks must be valid numbers.", "danger")
            return render_template("admin_examination_form.html", action="Add", courses=courses, exam=None)

        exam = Examination(
            course_id=int(course_id),
            exam_name=exam_name,
            exam_type=exam_type,
            duration_minutes=duration,
            max_marks=max_marks,
            slot_creation_start=cr_start,
            slot_creation_end=cr_end,
            slot_booking_start=bk_start,
            slot_booking_end=bk_end,
            status=status,
            slot_creation_open=True,
            slot_booking_open=True,
            results_published=False,
        )
        db.session.add(exam)
        db.session.commit()
        flash(f"Examination '{exam_name}' created successfully!", "success")
        return redirect(url_for("admin_examinations"))

    return render_template("admin_examination_form.html", action="Add", courses=courses, exam=None)


@app.route("/admin/examinations/edit/<int:exam_id>", methods=["GET", "POST"])
def admin_edit_examination(exam_id):
    if "user_id" not in session or session.get("role") != "admin":
        flash("Admin privileges required.", "danger")
        return redirect(url_for("login"))

    exam = db.session.get(Examination, exam_id)
    if not exam:
        flash("Examination not found.", "danger")
        return redirect(url_for("admin_examinations"))

    courses = Course.query.all()

    if request.method == "POST":
        exam.exam_name           = request.form.get("exam_name", exam.exam_name).strip()
        exam.exam_type           = request.form.get("exam_type", exam.exam_type)
        exam.duration_minutes    = int(request.form.get("duration_minutes", exam.duration_minutes))
        exam.max_marks           = float(request.form.get("max_marks", exam.max_marks))
        exam.slot_creation_start = request.form.get("slot_creation_start", exam.slot_creation_start).strip()
        exam.slot_creation_end   = request.form.get("slot_creation_end", exam.slot_creation_end).strip()
        exam.slot_booking_start  = request.form.get("slot_booking_start", exam.slot_booking_start).strip()
        exam.slot_booking_end    = request.form.get("slot_booking_end", exam.slot_booking_end).strip()
        exam.status              = request.form.get("status", exam.status)
        db.session.commit()
        flash("Examination updated successfully!", "success")
        return redirect(url_for("admin_examinations"))

    return render_template("admin_examination_form.html", action="Edit", courses=courses, exam=exam)


@app.route("/admin/examinations/delete/<int:exam_id>", methods=["POST"])
def admin_delete_examination(exam_id):
    if "user_id" not in session or session.get("role") != "admin":
        flash("Admin privileges required.", "danger")
        return redirect(url_for("login"))

    exam = db.session.get(Examination, exam_id)
    if not exam:
        flash("Examination not found.", "danger")
        return redirect(url_for("admin_examinations"))

    if exam.bookings:
        flash("Cannot delete an examination that already has student bookings.", "danger")
        return redirect(url_for("admin_examinations"))

    db.session.delete(exam)
    db.session.commit()
    flash("Examination removed.", "info")
    return redirect(url_for("admin_examinations"))


@app.route("/admin/slots")
def admin_slots():
    user = get_current_user()
    if not user or user.role != "admin":
        flash("Admin privileges required.", "danger")
        return redirect(url_for("login"))

    exam_id = request.args.get("exam_id", "").strip()
    status_filter = request.args.get("status", "").strip()

    query = ExaminationSlot.query.join(Examination)
    if exam_id.isdigit():
        query = query.filter(ExaminationSlot.examination_id == int(exam_id))
    if status_filter in ("Available", "Full", "Cancelled", "Completed"):
        query = query.filter(ExaminationSlot.status == status_filter)

    slots = query.order_by(ExaminationSlot.slot_date.desc(), ExaminationSlot.start_time.asc()).all()
    exams = Examination.query.order_by(Examination.exam_name.asc()).all()

    return render_template(
        "admin_slots.html",
        slots=slots,
        exams=exams,
        selected_exam=exam_id,
        selected_status=status_filter,
    )


@app.route("/admin/examinations/toggle_slot_creation/<int:exam_id>")
def admin_toggle_slot_creation(exam_id):
    if "user_id" not in session or session.get("role") != "admin":
        return redirect(url_for("login"))
    exam = db.session.get(Examination, exam_id)
    if exam:
        exam.slot_creation_open = not exam.slot_creation_open
        db.session.commit()
        state = "OPEN" if exam.slot_creation_open else "CLOSED"
        flash(f"Slot creation is now {state} for '{exam.exam_name}'.", "info")
    return redirect(url_for("admin_examinations"))


@app.route("/admin/examinations/toggle_booking/<int:exam_id>")
def admin_toggle_booking(exam_id):
    if "user_id" not in session or session.get("role") != "admin":
        return redirect(url_for("login"))
    exam = db.session.get(Examination, exam_id)
    if exam:
        exam.slot_booking_open = not exam.slot_booking_open
        db.session.commit()
        state = "OPEN" if exam.slot_booking_open else "CLOSED"
        flash(f"Student booking is now {state} for '{exam.exam_name}'.", "info")
    return redirect(url_for("admin_examinations"))


@app.route("/admin/examinations/toggle_results/<int:exam_id>", methods=["POST"])
def admin_toggle_results(exam_id):
    if "user_id" not in session or session.get("role") != "admin":
        flash("Admin privileges required.", "danger")
        return redirect(url_for("login"))
    exam = db.session.get(Examination, exam_id)
    if not exam:
        flash("Examination not found.", "danger")
        return redirect(url_for("admin_examinations"))
    exam.results_published = not exam.results_published
    db.session.commit()
    state = "PUBLISHED" if exam.results_published else "HIDDEN"
    flash(f"Results are now {state} for '{exam.exam_name}'.", "info")
    return redirect(url_for("admin_examinations"))



@app.route("/admin/examinations/<int:exam_id>/rubrics", methods=["GET", "POST"])
def admin_manage_rubrics(exam_id):
    if "user_id" not in session or session.get("role") != "admin":
        flash("Admin privileges required.", "danger")
        return redirect(url_for("login"))

    exam = db.session.get(Examination, exam_id)
    if not exam:
        flash("Examination not found.", "danger")
        return redirect(url_for("admin_examinations"))

    if request.method == "POST":
        name        = request.form.get("criterion_name", "").strip()
        max_m       = request.form.get("max_marks", "")
        weightage   = request.form.get("weightage", "")
        description = request.form.get("description", "").strip()

        if not name or not max_m:
            flash("Criterion Name and Maximum Marks are required.", "danger")
        else:
            try:
                max_m     = float(max_m)
                weightage = float(weightage) if weightage else max_m
                rubric    = RubricCriterion(
                    examination_id=exam.id,
                    criterion_name=name,
                    max_marks=max_m,
                    weightage=weightage,
                    description=description,
                )
                db.session.add(rubric)
                db.session.commit()
                flash(f"Rubric criterion '{name}' added!", "success")
                return redirect(url_for("admin_manage_rubrics", exam_id=exam.id))
            except ValueError:
                flash("Marks and weightage must be numeric values.", "danger")

    rubrics            = RubricCriterion.query.filter_by(examination_id=exam.id).all()
    total_rubric_marks = sum(r.max_marks for r in rubrics)

    return render_template("admin_rubrics.html", exam=exam, rubrics=rubrics,
                           total_rubric_marks=total_rubric_marks)


@app.route("/admin/rubrics/delete/<int:rubric_id>", methods=["POST"])
def admin_delete_rubric(rubric_id):
    if "user_id" not in session or session.get("role") != "admin":
        flash("Admin privileges required.", "danger")
        return redirect(url_for("login"))

    rubric = db.session.get(RubricCriterion, rubric_id)
    if rubric:
        exam_id = rubric.examination_id
        db.session.delete(rubric)
        db.session.commit()
        flash("Rubric criterion removed.", "info")
        return redirect(url_for("admin_manage_rubrics", exam_id=exam_id))

    return redirect(url_for("admin_examinations"))



@app.route("/admin/examiners")
def admin_examiners():
    if "user_id" not in session or session.get("role") != "admin":
        flash("Admin privileges required.", "danger")
        return redirect(url_for("login"))

    search_query = request.args.get("q", "").strip()
    if search_query:
        examiners = User.query.filter(
            User.role == "examiner",
            (User.full_name.ilike(f"%{search_query}%")) |
            (User.email.ilike(f"%{search_query}%")) |
            (User.department.ilike(f"%{search_query}%"))
        ).all()
    else:
        examiners = User.query.filter_by(role="examiner").all()

    return render_template("admin_examiners.html", examiners=examiners, search_query=search_query)


@app.route("/admin/examiners/approve/<int:user_id>")
def admin_approve_examiner(user_id):
    if "user_id" not in session or session.get("role") != "admin":
        flash("Admin privileges required.", "danger")
        return redirect(url_for("login"))

    examiner = db.session.get(User, user_id)
    if examiner and examiner.role == "examiner":
        examiner.approved  = True
        examiner.is_active = True
        db.session.commit()
        flash(f"Examiner '{examiner.full_name}' has been approved successfully! They can now log in.", "success")

    return redirect(url_for("admin_examiners"))


@app.route("/admin/examiners/toggle_active/<int:user_id>")
def admin_toggle_examiner_active(user_id):
    if "user_id" not in session or session.get("role") != "admin":
        flash("Admin privileges required.", "danger")
        return redirect(url_for("login"))

    examiner = db.session.get(User, user_id)
    if examiner and examiner.role == "examiner":
        examiner.is_active = not examiner.is_active
        db.session.commit()
        status_text = "activated" if examiner.is_active else "deactivated"
        flash(f"Examiner '{examiner.full_name}' has been {status_text}.", "info")

    return redirect(url_for("admin_examiners"))


@app.route("/admin/examinations/<int:exam_id>/assign", methods=["GET", "POST"])
def admin_assign_examiner(exam_id):
    if "user_id" not in session or session.get("role") != "admin":
        flash("Admin privileges required.", "danger")
        return redirect(url_for("login"))

    exam = db.session.get(Examination, exam_id)
    if not exam:
        flash("Examination not found.", "danger")
        return redirect(url_for("admin_examinations"))

    approved_examiners = User.query.filter_by(role="examiner", approved=True, is_active=True).all()

    if request.method == "POST":
        selected_ids = [int(i) for i in request.form.getlist("examiner_ids")]

        ExamExaminer.query.filter_by(examination_id=exam.id).delete()
        for ex_id in selected_ids:
            db.session.add(ExamExaminer(examination_id=exam.id, examiner_id=ex_id))

        db.session.commit()
        flash(f"Examiner assignments updated for '{exam.exam_name}'!", "success")
        return redirect(url_for("admin_examinations"))

    current_assigned = [a.examiner_id for a in exam.assigned_examiners]

    return render_template(
        "admin_assign_examiner.html",
        exam=exam,
        examiners=approved_examiners,
        assigned_ids=current_assigned,
    )



@app.route("/admin/bookings")
def admin_bookings():
    if "user_id" not in session or session.get("role") != "admin":
        flash("Admin privileges required.", "danger")
        return redirect(url_for("login"))

    q             = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "").strip()
    exam_filter   = request.args.get("exam_id", "").strip()

    query = Booking.query.join(User, Booking.student_id == User.id)\
                         .join(Examination, Booking.examination_id == Examination.id)\
                         .join(Course, Examination.course_id == Course.id)

    if q:
        like = f"%{q}%"
        query = query.filter(
            db.or_(
                User.full_name.ilike(like),
                User.email.ilike(like),
                User.roll_number.ilike(like),
                Examination.exam_name.ilike(like),
                Course.course_code.ilike(like),
            )
        )
    if status_filter in ("Booked", "Cancelled", "Completed"):
        query = query.filter(Booking.status == status_filter)
    if exam_filter.isdigit():
        query = query.filter(Booking.examination_id == int(exam_filter))

    bookings = query.order_by(Booking.booking_date.desc()).all()
    exams    = Examination.query.order_by(Examination.exam_name.asc()).all()

    return render_template(
        "admin_bookings.html",
        bookings=bookings,
        exams=exams,
        q=q,
        selected_status=status_filter,
        selected_exam=exam_filter,
    )


@app.route("/admin/bookings/<int:booking_id>/reschedule", methods=["GET", "POST"])
def admin_reschedule_booking(booking_id):
    if "user_id" not in session or session.get("role") != "admin":
        flash("Admin privileges required.", "danger")
        return redirect(url_for("login"))

    booking = db.session.get(Booking, booking_id)
    if not booking:
        flash("Booking not found.", "danger")
        return redirect(url_for("admin_bookings"))

    if booking.status != "Booked" or booking.evaluation is not None:
        flash("Only active, unevaluated bookings can be rescheduled.", "warning")
        return redirect(url_for("admin_bookings"))

    exam = booking.examination
    available_slots = ExaminationSlot.query.filter(
        ExaminationSlot.examination_id == exam.id,
        ExaminationSlot.id != booking.slot_id,
        ExaminationSlot.available_seats > 0,
        ExaminationSlot.status == "Available",
    ).order_by(ExaminationSlot.slot_date.asc(), ExaminationSlot.start_time.asc()).all()

    if request.method == "POST":
        new_slot_id = request.form.get("new_slot_id", "")
        reason      = request.form.get("reason", "").strip() or "Administrative schedule adjustment"

        if not new_slot_id.isdigit():
            flash("Please select a target examination slot.", "danger")
            return render_template("admin_reschedule_booking.html",
                                   booking=booking, available_slots=available_slots)

        target_slot = db.session.get(ExaminationSlot, int(new_slot_id))
        if not target_slot or target_slot.examination_id != exam.id \
                or target_slot.available_seats <= 0 or target_slot.status != "Available":
            flash("The selected slot is no longer available.", "danger")
            return render_template("admin_reschedule_booking.html",
                                   booking=booking, available_slots=available_slots)

        old_slot = booking.slot

        if old_slot.available_seats < old_slot.max_capacity:
            old_slot.available_seats += 1
        if old_slot.status == "Full":
            old_slot.status = "Available"

        target_slot.available_seats -= 1
        if target_slot.available_seats == 0:
            target_slot.status = "Full"

        booking.slot_id = target_slot.id

        audit = AuditLog(
            action="Reschedule Booking",
            entity_type="Booking",
            entity_id=booking.id,
            performed_by_id=session["user_id"],
            details=(
                f"Rescheduled {booking.student.full_name} "
                f"from Slot #{old_slot.id} ({old_slot.slot_date} {old_slot.start_time}-{old_slot.end_time}) "
                f"to Slot #{target_slot.id} ({target_slot.slot_date} {target_slot.start_time}-{target_slot.end_time})"
            ),
            reason=reason,
        )
        db.session.add(audit)
        db.session.commit()

        flash(f"Booking #{booking.id} rescheduled successfully to {target_slot.slot_date} ({target_slot.start_time})!", "success")
        return redirect(url_for("admin_bookings"))

    return render_template("admin_reschedule_booking.html", booking=booking, available_slots=available_slots)


@app.route("/admin/slots/<int:slot_id>/reassign", methods=["GET", "POST"])
def admin_reassign_slot_examiner(slot_id):
    if "user_id" not in session or session.get("role") != "admin":
        flash("Admin privileges required.", "danger")
        return redirect(url_for("login"))

    slot = db.session.get(ExaminationSlot, slot_id)
    if not slot:
        flash("Slot not found.", "danger")
        return redirect(url_for("admin_examinations"))

    approved_examiners = User.query.filter_by(role="examiner", approved=True, is_active=True)\
                                   .order_by(User.full_name.asc()).all()

    if request.method == "POST":
        new_examiner_id = request.form.get("examiner_id", "")
        reason          = request.form.get("reason", "").strip() or "Administrative examiner reassignment"

        if not new_examiner_id.isdigit():
            flash("Please select an approved examiner.", "danger")
            return render_template("admin_reassign_examiner.html",
                                   slot=slot, examiners=approved_examiners)

        new_examiner = db.session.get(User, int(new_examiner_id))
        if not new_examiner or new_examiner.role != "examiner" \
                or not new_examiner.approved or not new_examiner.is_active:
            flash("Invalid examiner selected.", "danger")
            return render_template("admin_reassign_examiner.html",
                                   slot=slot, examiners=approved_examiners)

        old_examiner = slot.examiner
        if old_examiner.id == new_examiner.id:
            flash("That examiner is already assigned to this slot.", "info")
            return redirect(url_for("admin_bookings"))

        slot.examiner_id = new_examiner.id

        if not ExamExaminer.query.filter_by(examination_id=slot.examination_id,
                                            examiner_id=new_examiner.id).first():
            db.session.add(ExamExaminer(examination_id=slot.examination_id,
                                        examiner_id=new_examiner.id))

        audit = AuditLog(
            action="Reassign Examiner",
            entity_type="ExaminationSlot",
            entity_id=slot.id,
            performed_by_id=session["user_id"],
            details=(
                f"Slot #{slot.id} ({slot.slot_date} {slot.start_time}-{slot.end_time}) "
                f"reassigned from {old_examiner.full_name} to {new_examiner.full_name}"
            ),
            reason=reason,
        )
        db.session.add(audit)
        db.session.commit()

        flash(f"Slot #{slot.id} reassigned successfully to {new_examiner.full_name}!", "success")
        return redirect(url_for("admin_bookings"))

    return render_template("admin_reassign_examiner.html", slot=slot, examiners=approved_examiners)


@app.route("/admin/bookings/<int:booking_id>/cancel", methods=["POST"])
def admin_cancel_booking(booking_id):
    if "user_id" not in session or session.get("role") != "admin":
        flash("Admin privileges required.", "danger")
        return redirect(url_for("login"))

    booking = db.session.get(Booking, booking_id)
    if not booking:
        flash("Booking not found.", "danger")
        return redirect(url_for("admin_bookings"))

    if booking.status != "Booked" or booking.evaluation is not None:
        flash("Only active, unevaluated bookings can be cancelled.", "warning")
        return redirect(url_for("admin_bookings"))

    reason = request.form.get("reason", "").strip() or "Administrative cancellation"
    slot   = booking.slot

    booking.status = "Cancelled"

    if slot.available_seats < slot.max_capacity:
        slot.available_seats += 1
    if slot.status == "Full":
        slot.status = "Available"

    audit = AuditLog(
        action="Admin Cancel Booking",
        entity_type="Booking",
        entity_id=booking.id,
        performed_by_id=session["user_id"],
        details=f"Admin cancelled Booking #{booking.id} for {booking.student.full_name} in Slot #{slot.id}",
        reason=reason,
    )
    db.session.add(audit)
    db.session.commit()

    flash(f"Booking #{booking.id} cancelled by Admin and seat capacity restored.", "info")
    return redirect(url_for("admin_bookings"))


@app.route("/admin/users")
def admin_users():
    if "user_id" not in session or session.get("role") != "admin":
        flash("Admin privileges required.", "danger")
        return redirect(url_for("login"))

    role_filter  = request.args.get("role", "all")
    search_query = request.args.get("q", "").strip()

    query = User.query.filter(User.role != "admin")
    if role_filter in ("student", "examiner"):
        query = query.filter_by(role=role_filter)
    if search_query:
        query = query.filter(
            (User.full_name.ilike(f"%{search_query}%")) |
            (User.email.ilike(f"%{search_query}%")) |
            (User.roll_number.ilike(f"%{search_query}%"))
        )

    users = query.order_by(User.created_at.desc()).all()
    return render_template("admin_users.html", users=users,
                           role_filter=role_filter, search_query=search_query)



@app.route("/admin/audit_logs")
def admin_audit_logs():
    if "user_id" not in session or session.get("role") != "admin":
        flash("Admin privileges required.", "danger")
        return redirect(url_for("login"))

    action_filter = request.args.get("action", "").strip()
    q             = request.args.get("q", "").strip()

    query = AuditLog.query.order_by(AuditLog.created_at.desc())
    if action_filter:
        query = query.filter_by(action=action_filter)
    if q:
        like = f"%{q}%"
        query = query.filter(
            db.or_(
                AuditLog.details.ilike(like),
                AuditLog.reason.ilike(like),
            )
        )

    logs    = query.all()
    actions = [r[0] for r in db.session.query(AuditLog.action).distinct().all()]

    return render_template("admin_audit_logs.html", logs=logs, actions=actions,
                           selected_action=action_filter, q=q)


# Examiner routes
@app.route("/examiner/dashboard")
def examiner_dashboard():
    user = get_current_user()
    if not user or user.role != "examiner":
        flash("Access denied. Examiner privileges required.", "danger")
        return redirect(url_for("login"))

    examiner_id   = session["user_id"]
    assigned      = ExamExaminer.query.filter_by(examiner_id=examiner_id).all()
    assigned_exams = [a.examination for a in assigned]

    created_slots = ExaminationSlot.query.filter_by(examiner_id=examiner_id)\
                                         .order_by(ExaminationSlot.slot_date.asc(),
                                                   ExaminationSlot.start_time.asc()).all()

    slot_ids = [s.id for s in created_slots]

    booked_count = (
        Booking.query.filter(Booking.slot_id.in_(slot_ids),
                             Booking.status.in_(["Booked", "Completed"])).count()
        if slot_ids else 0
    )

    pending_eval_count = 0
    if slot_ids:
        booked_rows        = Booking.query.filter(Booking.slot_id.in_(slot_ids),
                                                  Booking.status == "Booked").all()
        pending_eval_count = sum(1 for b in booked_rows if not b.evaluation)

    stats = {
        "assigned_exams_count":    len(assigned_exams),
        "created_slots_count":     len(created_slots),
        "booked_students_count":   booked_count,
        "pending_evaluations_count": pending_eval_count,
    }

    creation_open_map = {e.id: slot_creation_allowed(e) for e in assigned_exams}
    slot_editable_map = {
        s.id: (booking_before_start(s.examination) and len(s.bookings) == 0 and s.status != "Cancelled")
        for s in created_slots
    }

    return render_template(
        "examiner_dashboard.html",
        stats=stats,
        assigned_exams=assigned_exams,
        created_slots=created_slots,
        creation_open_map=creation_open_map,
        slot_editable_map=slot_editable_map,
    )


@app.route("/examiner/exams/<int:exam_id>/slots/add", methods=["GET", "POST"])
def examiner_add_slot(exam_id):
    user = get_current_user()
    if not user or user.role != "examiner":
        flash("Access denied. Examiner privileges required.", "danger")
        return redirect(url_for("login"))

    examiner_id = session["user_id"]
    exam        = db.session.get(Examination, exam_id)
    if not exam:
        flash("Examination not found.", "danger")
        return redirect(url_for("examiner_dashboard"))

    if not ExamExaminer.query.filter_by(examination_id=exam.id, examiner_id=examiner_id).first():
        flash("You are not assigned to this examination.", "danger")
        return redirect(url_for("examiner_dashboard"))

    if not slot_creation_allowed(exam):
        flash("Slot creation is currently closed for this examination.", "warning")
        return redirect(url_for("examiner_dashboard"))

    if request.method == "POST":
        slot_date     = request.form.get("slot_date", "").strip()
        start_time    = request.form.get("start_time", "").strip()
        end_time      = request.form.get("end_time", "").strip()
        max_cap_raw   = request.form.get("max_capacity", "1")

        try:
            datetime.strptime(slot_date, "%Y-%m-%d")
            t_start      = datetime.strptime(start_time, "%H:%M")
            t_end        = datetime.strptime(end_time, "%H:%M")
            max_capacity = int(max_cap_raw)
        except ValueError:
            flash("Please provide valid date, time, and capacity values.", "danger")
            return render_template("examiner_slot_form.html", action="Create", exam=exam, slot=None)

        if t_end <= t_start:
            flash("End time must be after start time.", "danger")
            return render_template("examiner_slot_form.html", action="Create", exam=exam, slot=None)

        if max_capacity < 1:
            flash("Maximum student capacity must be at least 1.", "danger")
            return render_template("examiner_slot_form.html", action="Create", exam=exam, slot=None)

        new_slot = ExaminationSlot(
            examination_id=exam.id,
            examiner_id=examiner_id,
            slot_date=slot_date,
            start_time=start_time,
            end_time=end_time,
            max_capacity=max_capacity,
            available_seats=max_capacity,
            status="Available",
        )
        db.session.add(new_slot)
        db.session.commit()
        flash("Examination slot created successfully!", "success")
        return redirect(url_for("examiner_dashboard"))

    return render_template("examiner_slot_form.html", action="Create", exam=exam, slot=None)


@app.route("/examiner/slots/edit/<int:slot_id>", methods=["GET", "POST"])
def examiner_edit_slot(slot_id):
    user = get_current_user()
    if not user or user.role != "examiner":
        flash("Access denied. Examiner privileges required.", "danger")
        return redirect(url_for("login"))

    examiner_id = session["user_id"]
    slot        = db.session.get(ExaminationSlot, slot_id)

    if not slot or slot.examiner_id != examiner_id:
        flash("Slot not found or you do not have permission to edit it.", "danger")
        return redirect(url_for("examiner_dashboard"))

    exam = slot.examination
    if not booking_before_start(exam) or len(slot.bookings) > 0:
        flash("Slots cannot be updated after student booking starts or once bookings exist.", "warning")
        return redirect(url_for("examiner_dashboard"))

    if request.method == "POST":
        slot_date   = request.form.get("slot_date", "").strip()
        start_time  = request.form.get("start_time", "").strip()
        end_time    = request.form.get("end_time", "").strip()
        max_cap_raw = request.form.get("max_capacity", "1")

        try:
            datetime.strptime(slot_date, "%Y-%m-%d")
            t_start      = datetime.strptime(start_time, "%H:%M")
            t_end        = datetime.strptime(end_time, "%H:%M")
            max_capacity = int(max_cap_raw)
        except ValueError:
            flash("Please provide valid date, time, and capacity values.", "danger")
            return render_template("examiner_slot_form.html", action="Edit", exam=exam, slot=slot)

        if t_end <= t_start:
            flash("End time must be after start time.", "danger")
            return render_template("examiner_slot_form.html", action="Edit", exam=exam, slot=slot)

        if max_capacity < 1:
            flash("Maximum student capacity must be at least 1.", "danger")
            return render_template("examiner_slot_form.html", action="Edit", exam=exam, slot=slot)

        slot.slot_date       = slot_date
        slot.start_time      = start_time
        slot.end_time        = end_time
        slot.max_capacity    = max_capacity
        slot.available_seats = max_capacity
        db.session.commit()
        flash("Slot updated successfully!", "success")
        return redirect(url_for("examiner_dashboard"))

    return render_template("examiner_slot_form.html", action="Edit", exam=exam, slot=slot)


@app.route("/examiner/slots/delete/<int:slot_id>", methods=["POST"])
def examiner_delete_slot(slot_id):
    user = get_current_user()
    if not user or user.role != "examiner":
        flash("Access denied. Examiner privileges required.", "danger")
        return redirect(url_for("login"))

    examiner_id = session["user_id"]
    slot        = db.session.get(ExaminationSlot, slot_id)

    if not slot or slot.examiner_id != examiner_id:
        flash("Slot not found or you do not have permission to delete it.", "danger")
        return redirect(url_for("examiner_dashboard"))

    exam = slot.examination
    if not booking_before_start(exam) or len(slot.bookings) > 0:
        flash("Slots cannot be removed after student booking starts or once bookings exist.", "warning")
        return redirect(url_for("examiner_dashboard"))

    db.session.delete(slot)
    db.session.commit()
    flash("Examination slot removed.", "info")
    return redirect(url_for("examiner_dashboard"))


@app.route("/examiner/slots/<int:slot_id>/students")
def examiner_slot_students(slot_id):
    user = get_current_user()
    if not user or user.role != "examiner":
        flash("Access denied. Examiner privileges required.", "danger")
        return redirect(url_for("login"))

    examiner_id = session["user_id"]
    slot        = db.session.get(ExaminationSlot, slot_id)

    if not slot or slot.examiner_id != examiner_id:
        flash("Slot not found or access denied.", "danger")
        return redirect(url_for("examiner_dashboard"))

    bookings = Booking.query.filter_by(slot_id=slot.id).order_by(Booking.booking_date.asc()).all()
    return render_template("examiner_slot_students.html", slot=slot, bookings=bookings)


@app.route("/examiner/evaluate/<int:booking_id>", methods=["GET", "POST"])
def examiner_evaluate_booking(booking_id):
    user = get_current_user()
    if not user or user.role != "examiner":
        flash("Access denied. Examiner privileges required.", "danger")
        return redirect(url_for("login"))

    examiner_id = session["user_id"]
    booking     = db.session.get(Booking, booking_id)

    if not booking:
        flash("Booking not found.", "danger")
        return redirect(url_for("examiner_dashboard"))

    if booking.slot.examiner_id != examiner_id:
        flash("You can only evaluate students in your own assigned slots.", "danger")
        return redirect(url_for("examiner_dashboard"))

    if booking.status == "Cancelled":
        flash("Cancelled bookings cannot be evaluated.", "warning")
        return redirect(url_for("examiner_slot_students", slot_id=booking.slot_id))

    exam            = booking.examination
    rubrics         = RubricCriterion.query.filter_by(examination_id=exam.id)\
                                           .order_by(RubricCriterion.id.asc()).all()
    evaluation      = booking.evaluation
    existing_scores = {cs.criterion_id: cs.marks_obtained for cs in evaluation.scores} if evaluation else {}

    if request.method == "POST":
        remarks       = request.form.get("remarks", "").strip()
        entered_scores = []

        if rubrics:
            total_marks = 0.0
            for criterion in rubrics:
                raw_val = request.form.get(f"marks_{criterion.id}", "").strip()
                try:
                    val = float(raw_val)
                except ValueError:
                    flash(f"Please enter a valid mark for '{criterion.criterion_name}'.", "danger")
                    return render_template("examiner_evaluate.html", booking=booking, exam=exam,
                                           rubrics=rubrics, evaluation=evaluation,
                                           existing_scores=existing_scores)
                if val < 0 or val > criterion.max_marks:
                    flash(f"Marks for '{criterion.criterion_name}' must be between 0 and {criterion.max_marks}.", "danger")
                    return render_template("examiner_evaluate.html", booking=booking, exam=exam,
                                           rubrics=rubrics, evaluation=evaluation,
                                           existing_scores=existing_scores)
                entered_scores.append((criterion.id, val))
                total_marks += val
        else:
            raw_total = request.form.get("total_marks", "").strip()
            try:
                total_marks = float(raw_total)
            except ValueError:
                flash("Please enter a valid numeric total mark.", "danger")
                return render_template("examiner_evaluate.html", booking=booking, exam=exam,
                                       rubrics=rubrics, evaluation=evaluation,
                                       existing_scores=existing_scores)

        if total_marks < 0 or total_marks > exam.max_marks:
            flash(f"Total marks must be between 0 and {exam.max_marks}.", "danger")
            return render_template("examiner_evaluate.html", booking=booking, exam=exam,
                                   rubrics=rubrics, evaluation=evaluation,
                                   existing_scores=existing_scores)

        if evaluation:
            evaluation.total_marks  = round(total_marks, 2)
            evaluation.remarks      = remarks
            evaluation.evaluated_at = datetime.now()
            CriterionScore.query.filter_by(evaluation_id=evaluation.id).delete()
        else:
            evaluation = Evaluation(
                booking_id=booking.id,
                examination_id=exam.id,
                examiner_id=examiner_id,
                student_id=booking.student_id,
                total_marks=round(total_marks, 2),
                remarks=remarks,
            )
            db.session.add(evaluation)
            db.session.flush()  # get the new evaluation.id before adding scores

        for criterion_id, val in entered_scores:
            db.session.add(CriterionScore(
                evaluation_id=evaluation.id,
                criterion_id=criterion_id,
                marks_obtained=round(val, 2),
            ))

        booking.status = "Completed"
        db.session.commit()
        flash(f"Evaluation saved for {booking.student.full_name} ({round(total_marks, 2)} / {exam.max_marks})!", "success")
        return redirect(url_for("examiner_slot_students", slot_id=booking.slot_id))

    return render_template("examiner_evaluate.html", booking=booking, exam=exam,
                           rubrics=rubrics, evaluation=evaluation,
                           existing_scores=existing_scores)



# Student routes
@app.route("/student/dashboard")
def student_dashboard():
    if "user_id" not in session or session.get("role") != "student":
        flash("Access denied. Student privileges required.", "danger")
        return redirect(url_for("login"))

    student_id = session["user_id"]

    my_bookings = Booking.query.filter_by(student_id=student_id)\
                               .order_by(Booking.booking_date.desc()).all()

    open_exams = [
        e for e in Examination.query.filter_by(status="Booking Open", slot_booking_open=True).all()
        if booking_allowed(e)
    ]

    published_results = [
        ev for ev in Evaluation.query.filter_by(student_id=student_id).all()
        if ev.examination.results_published
    ]

    summary = {
        "available_exams_count":   len(open_exams),
        "active_bookings_count":   len([b for b in my_bookings if b.status == "Booked"]),
        "total_history_count":     len(my_bookings),
        "published_results_count": len(published_results),
    }

    cancellable_map = {b.id: cancellation_allowed(b) for b in my_bookings}

    return render_template(
        "student_dashboard.html",
        summary=summary,
        bookings=my_bookings,
        available_exams=open_exams,
        cancellable_map=cancellable_map,
    )


@app.route("/student/exams")
def student_exams():
    if "user_id" not in session or session.get("role") != "student":
        flash("Access denied. Student privileges required.", "danger")
        return redirect(url_for("login"))

    q         = request.args.get("q", "").strip()
    exam_type = request.args.get("exam_type", "").strip()
    course_id = request.args.get("course_id", "").strip()

    query = Examination.query.join(Course).filter(Examination.status != "Draft")

    if q:
        like = f"%{q}%"
        query = query.filter(
            db.or_(
                Examination.exam_name.ilike(like),
                Course.course_code.ilike(like),
                Course.course_name.ilike(like),
            )
        )
    if exam_type:
        query = query.filter(Examination.exam_type == exam_type)
    if course_id.isdigit():
        query = query.filter(Examination.course_id == int(course_id))

    exams           = query.order_by(Examination.slot_booking_start.asc(), Examination.exam_name.asc()).all()
    courses         = Course.query.filter_by(status="active").order_by(Course.course_code.asc()).all()
    booking_open_map = {e.id: booking_allowed(e) for e in exams}

    return render_template(
        "student_exams.html",
        exams=exams,
        courses=courses,
        booking_open_map=booking_open_map,
        q=q,
        selected_type=exam_type,
        selected_course=course_id,
    )


@app.route("/student/bookings")
def student_bookings():
    if "user_id" not in session or session.get("role") != "student":
        flash("Access denied. Student privileges required.", "danger")
        return redirect(url_for("login"))

    student_id    = session["user_id"]
    status_filter = request.args.get("status", "").strip()

    query = Booking.query.filter_by(student_id=student_id)
    if status_filter in ("Booked", "Cancelled", "Completed"):
        query = query.filter_by(status=status_filter)

    bookings        = query.order_by(Booking.booking_date.desc()).all()
    cancellable_map = {b.id: cancellation_allowed(b) for b in bookings}

    return render_template(
        "student_bookings.html",
        bookings=bookings,
        cancellable_map=cancellable_map,
        selected_status=status_filter,
    )


@app.route("/student/bookings/<int:booking_id>/cancel", methods=["POST"])
def student_cancel_booking(booking_id):
    if "user_id" not in session or session.get("role") != "student":
        flash("Access denied. Student privileges required.", "danger")
        return redirect(url_for("login"))

    student_id = session["user_id"]
    booking    = db.session.get(Booking, booking_id)

    if not booking or booking.student_id != student_id:
        flash("Booking not found or you do not have permission to cancel it.", "danger")
        return redirect(url_for("student_bookings"))

    if booking.status != "Booked":
        flash("Only active bookings can be cancelled.", "warning")
        return redirect(url_for("student_bookings"))

    if not cancellation_allowed(booking):
        if booking.evaluation is not None:
            flash("Cancellation deadline has passed or the booking has already been evaluated.", "warning")
        else:
            flash("Cancellation deadline has passed or the booking has already been evaluated.", "warning")
        return redirect(url_for("student_bookings"))

    slot           = booking.slot
    booking.status = "Cancelled"

    db.session.execute(
        db.update(ExaminationSlot)
        .where(
            ExaminationSlot.id == slot.id,
            ExaminationSlot.available_seats < ExaminationSlot.max_capacity,
        )
        .values(available_seats=ExaminationSlot.available_seats + 1)
    )
    db.session.flush()
    db.session.refresh(slot)
    if slot.status == "Full" and slot.available_seats > 0:
        slot.status = "Available"

    db.session.commit()
    flash("Booking cancelled successfully and seat capacity restored.", "info")
    return redirect(url_for("student_bookings"))


@app.route("/student/results")
def student_results():
    if "user_id" not in session or session.get("role") != "student":
        flash("Access denied. Student privileges required.", "danger")
        return redirect(url_for("login"))

    student_id = session["user_id"]

    published_evaluations = (
        Evaluation.query.join(Examination)
        .filter(
            Evaluation.student_id == student_id,
            Examination.results_published.is_(True),
        )
        .order_by(Evaluation.evaluated_at.desc())
        .all()
    )

    return render_template("student_results.html", evaluations=published_evaluations)


@app.route("/student/results/<int:evaluation_id>")
def student_result_detail(evaluation_id):
    if "user_id" not in session or session.get("role") != "student":
        flash("Access denied. Student privileges required.", "danger")
        return redirect(url_for("login"))

    student_id = session["user_id"]
    evaluation = db.session.get(Evaluation, evaluation_id)

    if not evaluation or evaluation.student_id != student_id:
        flash("Result not found or access denied.", "danger")
        return redirect(url_for("student_results"))

    if not evaluation.examination.results_published:
        flash("Results for this examination have not been published yet.", "warning")
        return redirect(url_for("student_results"))

    return render_template("student_results.html", evaluations=[evaluation], single_view=True)


@app.route("/student/exams/<int:exam_id>/slots")
def student_exam_slots(exam_id):
    if "user_id" not in session or session.get("role") != "student":
        flash("Access denied. Student privileges required.", "danger")
        return redirect(url_for("login"))

    student_id = session["user_id"]
    exam       = db.session.get(Examination, exam_id)
    if not exam:
        flash("Examination not found.", "danger")
        return redirect(url_for("student_dashboard"))

    slots = ExaminationSlot.query.filter(
        ExaminationSlot.examination_id == exam.id,
        ExaminationSlot.status != "Cancelled",
    ).order_by(ExaminationSlot.slot_date.asc(), ExaminationSlot.start_time.asc()).all()

    active_booking = Booking.query.filter_by(
        student_id=student_id, examination_id=exam.id, status="Booked"
    ).first()

    return render_template(
        "student_exam_slots.html",
        exam=exam,
        slots=slots,
        active_booking=active_booking,
        booking_open=booking_allowed(exam),
    )


@app.route("/student/slots/<int:slot_id>/book", methods=["POST"])
def student_book_slot(slot_id):
    if "user_id" not in session or session.get("role") != "student":
        flash("Access denied. Student privileges required.", "danger")
        return redirect(url_for("login"))

    student_id = session["user_id"]
    slot       = db.session.get(ExaminationSlot, slot_id)
    if not slot:
        flash("Examination slot not found.", "danger")
        return redirect(url_for("student_dashboard"))

    exam = slot.examination

    if not booking_allowed(exam):
        flash("Student slot booking is currently closed for this examination.", "warning")
        return redirect(url_for("student_exam_slots", exam_id=exam.id))

    existing_booking = Booking.query.filter(
        Booking.student_id == student_id,
        Booking.examination_id == exam.id,
        Booking.status.in_(["Booked", "Completed"]),
    ).first()
    if existing_booking:
        flash("You already have an active booking for this examination.", "warning")
        return redirect(url_for("student_exam_slots", exam_id=exam.id))

    if slot.available_seats <= 0 or slot.status != "Available":
        flash("Sorry, this slot is already full or unavailable.", "danger")
        return redirect(url_for("student_exam_slots", exam_id=exam.id))

    updated = db.session.execute(
        db.update(ExaminationSlot)
        .where(
            ExaminationSlot.id == slot.id,
            ExaminationSlot.available_seats > 0,
            ExaminationSlot.status == "Available",
        )
        .values(available_seats=ExaminationSlot.available_seats - 1)
    )

    if updated.rowcount == 0:
        db.session.rollback()
        flash("Sorry, this slot is already full or unavailable.", "danger")
        return redirect(url_for("student_exam_slots", exam_id=exam.id))

    db.session.refresh(slot)
    if slot.available_seats == 0:
        slot.status = "Full"

    new_booking = Booking(
        student_id=student_id,
        slot_id=slot.id,
        examination_id=exam.id,
        status="Booked",
    )
    db.session.add(new_booking)

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("You already have an active booking for this examination.", "warning")
        return redirect(url_for("student_exam_slots", exam_id=exam.id))

    flash(f"Slot booked successfully for {exam.exam_name} on {slot.slot_date} ({slot.start_time}-{slot.end_time})!", "success")
    return redirect(url_for("student_dashboard"))



# Database setup
with app.app_context():
    db.create_all()

    db.session.execute(
        db.text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_active_student_exam_booking "
            "ON bookings(student_id, examination_id) WHERE status = 'Booked'"
        )
    )
    db.session.commit()

    if not User.query.filter_by(role="admin").first():
        admin = User(
            full_name="System Administrator",
            email="admin@emp.iitm.ac.in",
            password=generate_password_hash("Admin@EMP2026"),
            role="admin",
            approved=True,
            is_active=True,
            department="IITM Examination Cell",
        )
        db.session.add(admin)
        db.session.commit()


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5001)
