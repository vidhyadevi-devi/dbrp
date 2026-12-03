
import hashlib
import hmac
import os
from pathlib import Path
from datetime import datetime

import joblib

from fastapi import FastAPI, Form, Request, Depends
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

import models
from database import Base, engine, get_db


# ==========================================
# CONFIGURATION
# ==========================================

ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "Admin@123"

MENTOR_ROLES = [
    "Technical Mentor",
    "Professional Counsellor",
    "Mental Counsellor",
]

MODEL_PATH = Path(__file__).resolve().parent / "burnout_model.pkl"
model = joblib.load(MODEL_PATH)

app = FastAPI(title="Developer Burnout Risk Predictor")

app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv(
        "SESSION_SECRET",
        "replace-this-with-a-long-random-secret"
    ),
)

app.mount("/static", StaticFiles(directory="static"), name="static")

templates = Jinja2Templates(directory="templates")

# Creates missing tables only.
# It does NOT migrate existing database tables.
Base.metadata.create_all(bind=engine)


# ==========================================
# PASSWORD HELPERS
# ==========================================

def hash_password(password: str) -> str:
    salt = os.urandom(16).hex()

    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        100_000,
    ).hex()

    return f"{salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, digest = stored.split("$", 1)

        check = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            100_000,
        ).hex()

        return hmac.compare_digest(check, digest)

    except (ValueError, AttributeError):
        return False


# ==========================================
# COMMON HELPERS
# ==========================================

def render(request: Request, name: str, context=None, status_code=200):
    return templates.TemplateResponse(
        request=request,
        name=name,
        context=context or {},
        status_code=status_code,
    )


def user_from_session(request: Request, db: Session):
    username = request.session.get("username")

    if not username:
        return None

    return db.get(models.User, username)


def mentor_from_session(request: Request, db: Session):
    if not request.session.get("mentor"):
        return None

    username = request.session.get("mentor_username")

    if not username:
        return None

    return (
        db.query(models.Mentor)
        .filter(models.Mentor.username == username)
        .first()
    )


# ==========================================
# HOME
# ==========================================

@app.get("/")
def home(request: Request):
    return render(request, "index.html")


# ==========================================
# USER REGISTRATION PAGE
# ==========================================

@app.get("/register")
def register_page(request: Request):
    return render(
        request,
        "register.html",
        {"error": None}
    )


# ==========================================
# USER REGISTRATION
# ==========================================

@app.post("/register")
def register(
    request: Request,
    username: str = Form(...),
    firstname: str = Form(...),
    lastname: str = Form(...),
    gender: str = Form(...),
    email: str = Form(...),
    mobile_no: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    username = username.strip()
    firstname = firstname.strip()
    lastname = lastname.strip()
    email = email.strip().lower()
    mobile_no = mobile_no.strip()

    def error(message):
        return render(
            request,
            "register.html",
            {"error": message},
            400
        )

    if not all([
        username,
        firstname,
        lastname,
        email,
        mobile_no,
        password
    ]):
        return error("Please fill in all fields.")

    if len(password) < 8:
        return error("Password must contain at least 8 characters.")

    if gender not in ("true", "false"):
        return error("Please select a valid gender.")

    if db.get(models.User, username):
        return error("Username already exists.")

    existing_mentor = (
        db.query(models.Mentor)
        .filter(models.Mentor.username == username)
        .first()
    )

    if existing_mentor:
        return error("This username is already used by a mentor.")

    if db.query(models.User).filter_by(email=email).first():
        return error("Email already registered.")

    if not mobile_no.isdigit() or not 10 <= len(mobile_no) <= 15:
        return error("Enter a valid mobile number.")

    stored = hash_password(password)

    try:
        db.add(models.User(
            username=username,
            firstname=firstname,
            lastname=lastname,
            gender=(gender == "true"),
            email=email,
            mobile_no=mobile_no,
            password=stored,
        ))

        db.add(models.Login(
            username=username,
            password=stored
        ))

        db.commit()

    except Exception:
        db.rollback()
        return error("Registration failed. Please try again.")

    return RedirectResponse(
        "/login?registered=1",
        status_code=303
    )


# ==========================================
# MENTOR REGISTRATION PAGE
# ==========================================

@app.get("/mentor/register")
def mentor_register_page(request: Request):
    return render(
        request,
        "mentor_register.html",
        {
            "error": None,
            "roles": MENTOR_ROLES
        }
    )


# ==========================================
# MENTOR REGISTRATION
# CONFIRM PASSWORD REMOVED
# ==========================================

@app.post("/mentor/register")
def mentor_register(
    request: Request,
    username: str = Form(...),
    full_name: str = Form(...),
    role: str = Form(...),
    availability: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    username = username.strip()
    full_name = full_name.strip()
    role = role.strip()
    availability = availability.strip()

    def error(message):
        return render(
            request,
            "mentor_register.html",
            {
                "error": message,
                "roles": MENTOR_ROLES
            },
            400
        )

    if not all([
        username,
        full_name,
        role,
        availability,
        password
    ]):
        return error("Please fill in all fields.")

    if len(username) < 3:
        return error("Username must contain at least 3 characters.")

    if len(password) < 8:
        return error("Password must contain at least 8 characters.")

    if role not in MENTOR_ROLES:
        return error("Please select a valid mentor role.")

    if db.get(models.User, username):
        return error("This username is already used by a user account.")

    existing_mentor = (
        db.query(models.Mentor)
        .filter(models.Mentor.username == username)
        .first()
    )

    if existing_mentor:
        return error("Mentor username already exists.")

    try:
        mentor = models.Mentor(
            username=username,
            password=hash_password(password),
            name=full_name,
            role=role,
            availability=availability,
        )

        db.add(mentor)
        db.commit()

    except Exception:
        db.rollback()
        return error("Mentor registration failed. Please try again.")

    return RedirectResponse(
        url="/login?mentor_registered=1",
        status_code=303
    )


# ==========================================
# LOGIN PAGE
# ==========================================

@app.get("/login")
def login_page(request: Request):
    return render(
        request,
        "login.html",
        {
            "error": None,
            "registered": request.query_params.get("registered"),
            "mentor_registered": request.query_params.get(
                "mentor_registered"
            ),
        }
    )


# ==========================================
# LOGIN
# ADMIN, MENTOR AND USER
# ==========================================

@app.post("/login")
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    username = username.strip()

    # ADMIN LOGIN
    if (
        username == ADMIN_USERNAME
        and hmac.compare_digest(password, ADMIN_PASSWORD)
    ):
        request.session.clear()
        request.session["admin"] = True

        return RedirectResponse(
            "/admin/dashboard",
            status_code=303
        )

    # MENTOR LOGIN
    mentor = (
        db.query(models.Mentor)
        .filter(models.Mentor.username == username)
        .first()
    )

    if mentor and verify_password(password, mentor.password):
        request.session.clear()
        request.session["mentor"] = True
        request.session["mentor_username"] = username

        return RedirectResponse(
            "/mentor/dashboard",
            status_code=303
        )

    # USER LOGIN
    login_record = db.get(models.Login, username)

    if (
        not login_record
        or not verify_password(password, login_record.password)
    ):
        return render(
            request,
            "login.html",
            {
                "error": "Wrong username or password.",
                "registered": None,
                "mentor_registered": None,
            },
            400
        )

    request.session.clear()
    request.session["username"] = username

    return RedirectResponse(
        "/dashboard",
        status_code=303
    )


# ==========================================
# LOGOUT
# ==========================================

@app.get("/logout")
def logout(request: Request):
    request.session.clear()

    return RedirectResponse("/", status_code=303)


@app.get("/mentor/logout")
def mentor_logout(request: Request):
    request.session.clear()

    return RedirectResponse("/", status_code=303)


# ==========================================
# USER DASHBOARD
# ==========================================

@app.get("/dashboard")
def dashboard(
    request: Request,
    db: Session = Depends(get_db)
):
    user = user_from_session(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    history = (
        db.query(models.Prediction)
        .filter(models.Prediction.username == user.username)
        .order_by(models.Prediction.id.desc())
        .all()
    )

    latest = history[0] if history else None
    chart_history = list(reversed(history))

    tip = None

    if latest:
        if latest.risk_level == "High":
            tip = (
                "Your burnout risk is high. Prioritize rest "
                "and consider speaking with a mentor."
            )

        elif latest.risk_level == "Medium":
            tip = (
                "Your burnout risk is moderate. Take regular "
                "breaks and maintain a healthy routine."
            )

        else:
            tip = (
                "Your burnout risk is low. Keep maintaining "
                "a balanced work routine."
            )

    return render(
        request,
        "User_dashboard.html",
        {
            "user": user,
            "history": history,
            "latest": latest,
            "tip": tip,
            "labels": [f"Entry {p.id}" for p in chart_history],
            "work": [p.work_hours for p in chart_history],
            "screen": [p.screen_time for p in chart_history],
            "sleep": [p.sleep_hours for p in chart_history],
            "total": len(history),
        }
    )


# ==========================================
# PREDICTION FORM
# ==========================================

@app.get("/predict")
def prediction_form(
    request: Request,
    db: Session = Depends(get_db)
):
    user = user_from_session(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    return render(
        request,
        "pred.html",
        {"user": user}
    )


# ==========================================
# MAKE PREDICTION
# ==========================================

@app.post("/predict")
def make_prediction(
    request: Request,
    day_type: str = Form(...),
    work_hours: float = Form(...),
    screen_time_hours: float = Form(...),
    meetings_count: int = Form(...),
    breaks_taken: int = Form(...),
    after_hours_work: float = Form(...),
    sleep_hours: float = Form(...),
    task_completion_rate: float = Form(...),
    db: Session = Depends(get_db),
):
    user = user_from_session(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    if day_type not in ("Weekday", "Weekend"):
        return RedirectResponse("/predict", status_code=303)

    values = [
        0 if day_type == "Weekday" else 1,
        work_hours,
        screen_time_hours,
        meetings_count,
        breaks_taken,
        after_hours_work,
        sleep_hours,
        task_completion_rate,
    ]

    prediction = model.predict([values])[0]

    try:
        db.add(models.Prediction(
            username=user.username,
            day_type=day_type,
            work_hours=work_hours,
            screen_time=screen_time_hours,
            meetings=meetings_count,
            breaks=breaks_taken,
            after_hours_work=after_hours_work,
            sleep_hours=sleep_hours,
            task_completion=task_completion_rate,
            risk_level=str(prediction),
        ))

        db.commit()

    except Exception:
        db.rollback()
        raise

    return RedirectResponse(
        "/prediction-result",
        status_code=303
    )


# ==========================================
# AVAILABLE MENTORS - USER PAGE
# ==========================================

@app.get("/available-mentors")
def available_mentors_page(
    request: Request,
    db: Session = Depends(get_db)
):
    user = user_from_session(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    mentor_records = (
        db.query(models.Mentor)
        .order_by(models.Mentor.name)
        .all()
    )

    mentor_data = []

    for mentor in mentor_records:
        availability = (
            db.query(models.MentorAvailability)
            .filter(
                models.MentorAvailability.mentor_id == mentor.mentor_id
            )
            .order_by(models.MentorAvailability.id)
            .all()
        )

        mentor_data.append({
            "mentor": mentor,
            "availability": availability
        })

    return render(
        request,
        "available_mentors.html",
        {
            "user": user,
            "mentors": mentor_data
        }
    )


# ==========================================
# PREDICTION RESULT
# ==========================================

@app.get("/prediction-result")
def prediction_result(
    request: Request,
    db: Session = Depends(get_db)
):
    user = user_from_session(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    prediction = (
        db.query(models.Prediction)
        .filter(models.Prediction.username == user.username)
        .order_by(models.Prediction.id.desc())
        .first()
    )

    return render(
        request,
        "prediction_result.html",
        {
            "user": user,
            "prediction": prediction
        }
    )


# ==========================================
# VISUALIZATION
# ==========================================

@app.get("/visualization")
def visualization(
    request: Request,
    db: Session = Depends(get_db)
):
    user = user_from_session(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    history = (
        db.query(models.Prediction)
        .filter(models.Prediction.username == user.username)
        .order_by(models.Prediction.id.asc())
        .all()
    )

    return render(
        request,
        "visualization.html",
        {
            "user": user,
            "labels": [f"Prediction {p.id}" for p in history],
            "work": [p.work_hours for p in history],
            "screen": [p.screen_time for p in history],
            "sleep": [p.sleep_hours for p in history],
            "risks": [p.risk_level for p in history],
            "meetings": [p.meetings for p in history],
            "breaks": [p.breaks for p in history],
        }
    )





@app.get("/request-session")
def request_session_page(
    request: Request,
    db: Session = Depends(get_db)
):
    user = user_from_session(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    return templates.TemplateResponse(
        "request_session.html",
        {
            "request": request,
            "user": user
        }
    )

# ==========================================
# ADMIN DASHBOARD
# ==========================================

@app.get("/admin/dashboard")
def admin_dashboard(request: Request):
    if not request.session.get("admin"):
        return RedirectResponse("/login", status_code=303)

    return render(request, "admin_dashboard.html")


@app.get("/admin/logout")
def admin_logout(request: Request):
    request.session.clear()

    return RedirectResponse("/login", status_code=303)


# ==========================================
# ADMIN VIEW USERS
# ==========================================

@app.get("/admin/users")
def admin_users(
    request: Request,
    db: Session = Depends(get_db)
):
    if not request.session.get("admin"):
        return RedirectResponse("/login", status_code=303)

    users = (
        db.query(models.User)
        .order_by(models.User.username.asc())
        .all()
    )

    return render(
        request,
        "admin_users.html",
        {"users": users}
    )


# ==========================================
# ADMIN DELETE USER
# ==========================================

@app.post("/admin/users/delete/{username}")
def admin_delete_user(
    username: str,
    request: Request,
    db: Session = Depends(get_db)
):
    if not request.session.get("admin"):
        return RedirectResponse("/login", status_code=303)

    user = db.get(models.User, username)

    if user:
        login_record = db.get(models.Login, username)

        if login_record:
            db.delete(login_record)

        db.query(models.Prediction).filter(
            models.Prediction.username == username
        ).delete(synchronize_session=False)

        db.delete(user)
        db.commit()

    return RedirectResponse(
        "/admin/users",
        status_code=303
    )


# ==========================================
# MENTOR DASHBOARD
# ==========================================

@app.get("/mentor/dashboard")
def mentor_dashboard(
    request: Request,
    db: Session = Depends(get_db)
):
    mentor = mentor_from_session(request, db)

    if not mentor:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)

    availability = (
        db.query(models.MentorAvailability)
        .filter(
            models.MentorAvailability.mentor_id == mentor.mentor_id
        )
        .order_by(models.MentorAvailability.id)
        .all()
    )

    return render(
        request,
        "mentor_dashboard.html",
        {
            "mentor": mentor,
            "availability": availability,
        }
    )


# ==========================================
# VIEW MENTOR PROFILE
# ==========================================

@app.get("/mentor/view-profile")
def view_mentor_profile(
    request: Request,
    db: Session = Depends(get_db)
):
    mentor = mentor_from_session(request, db)

    if not mentor:
        return RedirectResponse("/login", status_code=303)

    return render(
        request,
        "mentor_view_profile.html",
        {
            "mentor": mentor,
            "error": request.query_params.get("error"),
        }
    )


# ==========================================
# EDIT MENTOR PROFILE - DISPLAY
# ==========================================

@app.get("/mentor/edit-profile")
def edit_mentor_profile_page(
    request: Request,
    db: Session = Depends(get_db)
):
    mentor = mentor_from_session(request, db)

    if not mentor:
        return RedirectResponse("/login", status_code=303)

    return render(
        request,
        "mentor_edit_profile.html",
        {
            "mentor": mentor,
            "success": request.query_params.get("success"),
            "error": request.query_params.get("error"),
            "roles": MENTOR_ROLES,
        }
    )


# ==========================================
# EDIT MENTOR PROFILE - UPDATE
# ==========================================

@app.post("/mentor/profile/update")
def update_mentor_profile(
    request: Request,
    name: str = Form(""),
    full_name: str = Form(""),
    role: str = Form(...),
    availability: str = Form(...),
    db: Session = Depends(get_db),
):
    mentor = mentor_from_session(request, db)

    if not mentor:
        return RedirectResponse("/login", status_code=303)

    clean_name = (full_name or name).strip()
    role = role.strip()
    availability = availability.strip()

    if not clean_name or not role or not availability:
        return RedirectResponse(
            "/mentor/edit-profile?error=empty",
            status_code=303
        )

    if role not in MENTOR_ROLES:
        return RedirectResponse(
            "/mentor/edit-profile?error=role",
            status_code=303
        )

    mentor.name = clean_name
    mentor.role = role
    mentor.availability = availability

    try:
        db.commit()

    except Exception:
        db.rollback()

        return RedirectResponse(
            "/mentor/edit-profile?error=save",
            status_code=303
        )

    return RedirectResponse(
        "/mentor/edit-profile?success=1",
        status_code=303
    )


# ==========================================
# OLD MENTOR PROFILE URL
# ==========================================

@app.get("/mentor/profile")
def old_mentor_profile_url(
    request: Request,
    db: Session = Depends(get_db)
):
    if not mentor_from_session(request, db):
        return RedirectResponse("/login", status_code=303)

    return RedirectResponse(
        "/mentor/view-profile",
        status_code=303
    )


# ==========================================
# MENTOR SET AVAILABILITY - DISPLAY
# ==========================================

@app.get("/mentor/availability")
def mentor_availability_page(
    request: Request,
    db: Session = Depends(get_db)
):
    mentor = mentor_from_session(request, db)

    if not mentor:
        return RedirectResponse("/login", status_code=303)

    availability = (
        db.query(models.MentorAvailability)
        .filter(
            models.MentorAvailability.mentor_id == mentor.mentor_id
        )
        .order_by(models.MentorAvailability.id)
        .all()
    )

    return render(
        request,
        "mentor_availability.html",
        {
            "mentor": mentor,
            "availability": availability,
            "error": request.query_params.get("error"),
            "success": request.query_params.get("success"),
        }
    )


# ==========================================
# MENTOR SAVE AVAILABILITY
# ==========================================

@app.post("/mentor/availability")
def save_mentor_availability(
    request: Request,
    day: str = Form(...),
    start_time: str = Form(...),
    end_time: str = Form(...),
    session_duration: int = Form(...),
    db: Session = Depends(get_db),
):
    mentor = mentor_from_session(request, db)

    if not mentor:
        return RedirectResponse("/login", status_code=303)

    valid_days = [
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday"
    ]

    if day not in valid_days or session_duration not in (30, 45, 60):
        return RedirectResponse(
            "/mentor/availability?error=invalid",
            status_code=303
        )

    try:
        start = datetime.strptime(start_time, "%H:%M")
        end = datetime.strptime(end_time, "%H:%M")

        if end <= start:
            return RedirectResponse(
                "/mentor/availability?error=time",
                status_code=303
            )

    except ValueError:
        return RedirectResponse(
            "/mentor/availability?error=time",
            status_code=303
        )

    try:
        db.add(models.MentorAvailability(
            mentor_id=mentor.mentor_id,
            day=day,
            start_time=start_time,
            end_time=end_time,
            session_duration=session_duration,
        ))

        db.commit()

    except Exception:
        db.rollback()

        return RedirectResponse(
            "/mentor/availability?error=save",
            status_code=303
        )

    return RedirectResponse(
        "/mentor/availability?success=1",
        status_code=303
    )


# ==========================================
# USER VIEW PROFILE
# ==========================================

@app.get("/profile/view")
def view_profile(
    request: Request,
    db: Session = Depends(get_db)
):
    user = user_from_session(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    return render(
        request,
        "view_profile.html",
        {
            "user": user,
            "updated": request.query_params.get("updated"),
        }
    )


# ==========================================
# USER EDIT PROFILE
# ==========================================

@app.get("/profile/edit")
def edit_profile(
    request: Request,
    db: Session = Depends(get_db)
):
    user = user_from_session(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    return render(
        request,
        "edit_profile.html",
        {
            "user": user,
            "error": request.query_params.get("error"),
        }
    )


# ==========================================
# USER UPDATE PROFILE
# ==========================================

@app.post("/profile/update")
def update_profile(
    request: Request,
    firstname: str = Form(...),
    lastname: str = Form(...),
    email: str = Form(...),
    gender: str = Form(...),
    mobile_no: str = Form(...),
    password: str = Form(""),
    db: Session = Depends(get_db),
):
    user = user_from_session(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    firstname = firstname.strip()
    lastname = lastname.strip()
    email = email.strip().lower()
    mobile_no = mobile_no.strip()

    if not firstname or not lastname or not email or not mobile_no:
        return RedirectResponse(
            "/profile/edit?error=empty",
            status_code=303
        )

    if gender not in ("true", "false"):
        return RedirectResponse(
            "/profile/edit?error=gender",
            status_code=303
        )

    if not mobile_no.isdigit() or not 10 <= len(mobile_no) <= 15:
        return RedirectResponse(
            "/profile/edit?error=mobile",
            status_code=303
        )

    if password and len(password) < 8:
        return RedirectResponse(
            "/profile/edit?error=password",
            status_code=303
        )

    duplicate_email = db.query(models.User).filter(
        models.User.email == email,
        models.User.username != user.username
    ).first()

    if duplicate_email:
        return RedirectResponse(
            "/profile/edit?error=email",
            status_code=303
        )

    login_record = db.get(models.Login, user.username)

    user.firstname = firstname
    user.lastname = lastname
    user.email = email
    user.gender = gender == "true"
    user.mobile_no = mobile_no

    if password:
        stored = hash_password(password)
        user.password = stored

        if login_record:
            login_record.password = stored

    try:
        db.commit()

    except Exception:
        db.rollback()

        return RedirectResponse(
            "/profile/edit?error=update",
            status_code=303
        )

    return RedirectResponse(
        "/profile/view?updated=1",
        status_code=303
    )
