import hashlib
import hmac
import os
from pathlib import Path
from datetime import datetime

import joblib
from fastapi import FastAPI, Form, Request, Depends
from fastapi.responses import RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

import models
from database import Base, engine, get_db


# CONFIGURATION

ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "Admin@123"

MENTOR_ROLES = [
    "Technical Mentor",
    "Professional Counsellor",
    "Mental Counsellor"
]

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "burnout_model.pkl"

model = joblib.load(MODEL_PATH)

app = FastAPI(title="Developer Burnout Risk Predictor")

app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv(
        "SESSION_SECRET",
        "replace-this-with-a-long-random-secret"
    )
)

app.mount(
    "/static",
    StaticFiles(directory=str(BASE_DIR / "static")),
    name="static"
)

templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

Base.metadata.create_all(bind=engine)


# PASSWORD AND COMMON HELPERS

def hash_password(password: str) -> str:
    salt = os.urandom(16).hex()

    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt.encode(),
        100_000
    ).hex()

    return f"{salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, digest = stored.split("$", 1)

        check = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode(),
            salt.encode(),
            100_000
        ).hex()

        return hmac.compare_digest(check, digest)

    except (ValueError, AttributeError):
        return False


def render(request: Request, name: str, context=None, status_code=200):
    return templates.TemplateResponse(
        request=request,
        name=name,
        context=context or {},
        status_code=status_code
    )


def user_from_session(request: Request, db: Session):
    username = request.session.get("username")

    return db.get(models.User, username) if username else None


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


# WELLNESS HELPERS

def calculate_wellness_score(questionnaire):

    total = (
        (6 - questionnaire.stress)
        + questionnaire.mood
        + (6 - questionnaire.anxiety)
        + questionnaire.sleep
        + questionnaire.energy
        + questionnaire.work_life_balance
        + questionnaire.concentration
        + questionnaire.social_support
        + (6 - questionnaire.work_pressure)
        + questionnaire.overall_wellness
    )

    score = round(((total - 10) / 40) * 100)

    if score >= 80:
        level = "Excellent"
    elif score >= 60:
        level = "Good"
    elif score >= 40:
        level = "Moderate"
    else:
        level = "Needs Improvement"

    return score, level


def generate_wellness_notifications(questionnaire, db):

    messages = []

    checks = [
        (
            questionnaire.stress >= 4,
            "You reported a high stress level. Take a short break, relax, and return to your work when you feel ready."
        ),
        (
            questionnaire.anxiety >= 4,
            "You reported feeling anxious. Try a calm breathing exercise or a short relaxation activity."
        ),
        (
            questionnaire.mood <= 2,
            "Your mood seems low. Take some time for yourself and consider talking to someone you trust."
        ),
        (
            questionnaire.sleep <= 2,
            "Your sleep rating is low. Try to maintain a regular sleep routine and get enough rest."
        ),
        (
            questionnaire.energy <= 2,
            "Your energy level seems low. Take a short rest, drink some water, and avoid overworking."
        ),
        (
            questionnaire.work_life_balance <= 2,
            "Your work-life balance needs attention. Make time for personal activities and relaxation."
        ),
        (
            questionnaire.concentration <= 2,
            "You reported difficulty concentrating. Take a short break and return to your tasks with a fresh mind."
        ),
        (
            questionnaire.work_pressure >= 4,
            "You reported high work pressure. Try to organize your tasks and take regular breaks."
        )
    ]

    messages.extend(
        message
        for condition, message in checks
        if condition
    )

    _, level = calculate_wellness_score(questionnaire)

    if level == "Needs Improvement":
        messages.append(
            "Your overall wellness score needs attention. Consider relaxation activities or requesting mentor support."
        )

    elif level == "Moderate":
        messages.append(
            "Your wellness level is moderate. Continue improving your daily routine and make time for rest."
        )

    for message in messages:
        db.add(
            models.Notification(
                username=questionnaire.username,
                notification_text=message,
                is_read=False
            )
        )


def generate_recommendations(prediction, db):

    messages = []

    if prediction.risk_level == "High":
        messages.append(
            "Your burnout risk is High. Try reducing extra working hours and take enough rest."
        )

    elif prediction.risk_level == "Medium":
        messages.append(
            "Your burnout risk is Medium. Take regular breaks and maintain a balanced routine."
        )

    else:
        messages.append(
            "Your burnout risk is Low. Continue maintaining a healthy work routine."
        )

    if prediction.sleep_hours < 7:
        messages.append(
            f"You entered {prediction.sleep_hours} hours of sleep. Try to maintain a regular sleep schedule."
        )

    if prediction.breaks <= 1:
        messages.append(
            f"You have taken only {prediction.breaks} break(s). Take short breaks between work sessions."
        )

    if prediction.work_hours > 8:
        messages.append(
            "Your working hours are high. Try to maintain a better balance between work and personal activities."
        )

    if prediction.after_hours_work > 0:
        messages.append(
            "You are working after regular hours. Try to reduce extra work and spend time on personal activities."
        )

    if prediction.screen_time > 8:
        messages.append(
            "Your screen time is high. Take regular breaks away from the screen."
        )

    for message in messages:

        db.add(
            models.Suggestion(
                username=prediction.username,
                suggestion_text=message
            )
        )

        db.add(
            models.Notification(
                username=prediction.username,
                notification_text=message,
                is_read=False
            )
        )

    db.flush()


# HOME AND AUTHENTICATION

@app.get("/")
def home(request: Request):
    return render(request, "index.html")


@app.get("/register")
def register_page(request: Request):
    return render(
        request,
        "register.html",
        {"error": None}
    )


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
    db: Session = Depends(get_db)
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

    if db.query(models.Mentor).filter(
        models.Mentor.username == username
    ).first():
        return error("This username is already used by a mentor.")

    if db.query(models.User).filter_by(email=email).first():
        return error("Email already registered.")

    if not mobile_no.isdigit() or not 10 <= len(mobile_no) <= 15:
        return error("Enter a valid mobile number.")

    stored = hash_password(password)

    try:
        db.add(
            models.User(
                username=username,
                firstname=firstname,
                lastname=lastname,
                gender=(gender == "true"),
                email=email,
                mobile_no=mobile_no,
                password=stored
            )
        )

        db.add(
            models.Login(
                username=username,
                password=stored
            )
        )

        db.commit()

    except Exception as e:
        db.rollback()
        print("USER REGISTRATION ERROR:", repr(e), flush=True)

        return error("Registration failed. Please try again.")

    return RedirectResponse(
        "/login?registered=1",
        status_code=303
    )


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


@app.post("/mentor/register")
def mentor_register(
    request: Request,
    username: str = Form(...),
    full_name: str = Form(...),
    role: str = Form(...),
    availability: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db)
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

    if db.query(models.Mentor).filter(
        models.Mentor.username == username
    ).first():
        return error("Mentor username already exists.")

    try:
        db.add(
            models.Mentor(
                username=username,
                password=hash_password(password),
                name=full_name,
                role=role,
                availability=availability
            )
        )

        db.commit()

    except Exception as e:
        db.rollback()
        print("MENTOR REGISTRATION ERROR:", repr(e), flush=True)

        return error("Mentor registration failed. Please try again.")

    return RedirectResponse(
        "/login?mentor_registered=1",
        status_code=303
    )


@app.get("/login")
def login_page(request: Request):
    return render(
        request,
        "login.html",
        {
            "error": None,
            "registered": request.query_params.get("registered"),
            "mentor_registered": request.query_params.get("mentor_registered")
        }
    )


@app.post("/login")
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db)
):

    username = username.strip()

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
                "mentor_registered": None
            },
            400
        )

    request.session.clear()
    request.session["username"] = username

    return RedirectResponse(
        "/dashboard",
        status_code=303
    )

@app.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


@app.get("/mentor/logout")
def mentor_logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


@app.get("/admin/logout")
def admin_logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


# USER DASHBOARD AND PREDICTIONS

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
            tip = "Your burnout risk is high. Prioritize rest and consider speaking with a mentor."

        elif latest.risk_level == "Medium":
            tip = "Your burnout risk is moderate. Take regular breaks and maintain a healthy routine."

        else:
            tip = "Your burnout risk is low. Keep maintaining a balanced work routine."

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
            "total": len(history)
        }
    )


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
    db: Session = Depends(get_db)
):

    user = user_from_session(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    if (
        day_type not in ("Weekday", "Weekend")
        or min(
            work_hours,
            screen_time_hours,
            meetings_count,
            breaks_taken,
            after_hours_work,
            sleep_hours
        ) < 0
        or not 0 <= task_completion_rate <= 100
    ):
        return RedirectResponse("/predict", status_code=303)

    values = [
        0 if day_type == "Weekday" else 1,
        work_hours,
        screen_time_hours,
        meetings_count,
        breaks_taken,
        after_hours_work,
        sleep_hours,
        task_completion_rate
    ]

    try:

        prediction_result = model.predict([values])[0]

        prediction_record = models.Prediction(
            username=user.username,
            day_type=day_type,
            work_hours=work_hours,
            screen_time=screen_time_hours,
            meetings=meetings_count,
            breaks=breaks_taken,
            after_hours_work=after_hours_work,
            sleep_hours=sleep_hours,
            task_completion=task_completion_rate,
            risk_level=str(prediction_result)
        )

        db.add(prediction_record)
        db.flush()

        generate_recommendations(prediction_record, db)

        db.commit()

    except Exception as e:
        db.rollback()
        print("PREDICTION ERROR:", repr(e), flush=True)
        raise

    return RedirectResponse(
        "/prediction-result?notification=1",
        status_code=303
    )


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
            "breaks": [p.breaks for p in history]
        }
    )


@app.get("/history")
def history_table(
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

    return render(
        request,
        "history.html",
        {
            "user": user,
            "history": history,
            "latest": history[0] if history else None
        }
    )


# SESSION REQUESTS AND MENTOR DISCOVERY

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
            "mentors": mentor_data,
            "success": request.query_params.get("success"),
            "error": request.query_params.get("error")
        }
    )


@app.post("/request-session")
def create_session_request(
    request: Request,
    mentor_id: int = Form(...),
    availability_id: int = Form(...),
    db: Session = Depends(get_db)
):

    user = user_from_session(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    mentor = db.get(models.Mentor, mentor_id)

    if not mentor:
        return RedirectResponse(
            "/available-mentors?error=invalid",
            status_code=303
        )

    slot = (
        db.query(models.MentorAvailability)
        .filter(
            models.MentorAvailability.id == availability_id,
            models.MentorAvailability.mentor_id == mentor_id
        )
        .first()
    )

    if not slot:
        return RedirectResponse(
            "/available-mentors?error=invalid",
            status_code=303
        )

    existing = (
        db.query(models.SessionRequest)
        .filter(
            models.SessionRequest.username == user.username,
            models.SessionRequest.availability_id == availability_id
        )
        .first()
    )

    if existing:
        return RedirectResponse(
            "/available-mentors?error=already_requested",
            status_code=303
        )

    try:

        db.add(
            models.SessionRequest(
                username=user.username,
                mentor_id=mentor_id,
                availability_id=availability_id,
                message="Session request",
                status="Pending"
            )
        )

        db.commit()

    except Exception as e:
        db.rollback()
        print("SESSION REQUEST SAVE ERROR:", repr(e), flush=True)

        return RedirectResponse(
            "/available-mentors?error=save",
            status_code=303
        )

    return RedirectResponse(
        "/available-mentors?success=1",
        status_code=303
    )


@app.get("/my-session-requests")
def my_session_requests(
    request: Request,
    db: Session = Depends(get_db)
):

    user = user_from_session(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    items = (
        db.query(models.SessionRequest)
        .filter(models.SessionRequest.username == user.username)
        .order_by(models.SessionRequest.requested_at.desc())
        .all()
    )

    return render(
        request,
        "my_session_requests.html",
        {
            "user": user,
            "requests": items,
            "success": request.query_params.get("success"),
            "deleted": request.query_params.get("deleted"),
            "error": request.query_params.get("error")
        }
    )


@app.post("/my-session-requests/delete/{request_id}")
def delete_session_request(
    request_id: int,
    request: Request,
    db: Session = Depends(get_db)
):

    user = user_from_session(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    item = (
        db.query(models.SessionRequest)
        .filter(
            models.SessionRequest.request_id == request_id,
            models.SessionRequest.username == user.username
        )
        .first()
    )

    if not item:
        return RedirectResponse(
            "/my-session-requests?error=not_found",
            status_code=303
        )

    try:

        if item.mentor_response:
            db.delete(item.mentor_response)

        db.delete(item)
        db.commit()

    except Exception as e:
        db.rollback()
        print("DELETE SESSION REQUEST ERROR:", repr(e), flush=True)

        return RedirectResponse(
            "/my-session-requests?error=delete",
            status_code=303
        )

    return RedirectResponse(
        "/my-session-requests?deleted=1",
        status_code=303
    )


# WELLNESS GAMES

@app.get("/wellness-games")
def wellness_games_page(
    request: Request,
    db: Session = Depends(get_db)
):

    user = user_from_session(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    predictions = (
        db.query(models.Prediction)
        .filter(models.Prediction.username == user.username)
        .order_by(models.Prediction.id.desc())
        .all()
    )

    game_history = (
        db.query(models.WellnessProgress)
        .join(
            models.WellnessGame,
            models.WellnessProgress.game_id == models.WellnessGame.game_id
        )
        .filter(models.WellnessProgress.username == user.username)
        .order_by(models.WellnessProgress.played_at.desc())
        .all()
    )

    return render(
        request,
        "wellness_games.html",
        {
            "user": user,
            "latest": predictions[0] if predictions else None,
            "game_history": game_history
        }
    )


@app.post("/wellness-games/save-score")
def save_wellness_game_score(
    request: Request,
    game_name: str = Form(...),
    score: int = Form(...),
    db: Session = Depends(get_db)
):

    user = user_from_session(request, db)

    if not user:
        return JSONResponse(
            {
                "success": False,
                "message": "Please log in again."
            },
            status_code=401
        )

    game = (
        db.query(models.WellnessGame)
        .filter(models.WellnessGame.game_name == game_name)
        .first()
    )

    if not game:
        return JSONResponse(
            {
                "success": False,
                "message": "Game not found."
            },
            status_code=404
        )

    if score < 0:
        return JSONResponse(
            {
                "success": False,
                "message": "Invalid score."
            },
            status_code=400
        )

    try:

        record = models.WellnessProgress(
            username=user.username,
            game_id=game.game_id,
            score=score,
            progress=100
        )

        db.add(record)
        db.commit()
        db.refresh(record)

        return {
            "success": True,
            "game_name": game.game_name,
            "score": record.score,
            "progress": record.progress,
            "played_at": (
                record.played_at.strftime("%d-%m-%Y %I:%M %p")
                if record.played_at else ""
            )
        }

    except Exception as e:
        db.rollback()
        print("GAME SCORE SAVE ERROR:", repr(e), flush=True)

        return JSONResponse(
            {
                "success": False,
                "message": "Unable to save score."
            },
            status_code=500
        )


# WELLNESS QUESTIONNAIRE AND RESULTS

@app.get("/wellness/questionnaire")
def wellness_questionnaire_page(
    request: Request,
    db: Session = Depends(get_db)
):

    user = user_from_session(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    return render(
        request,
        "wellness_questionnaire.html",
        {
            "user": user,
            "success": request.query_params.get("success"),
            "error": request.query_params.get("error")
        }
    )


@app.post("/wellness/questionnaire")
def save_wellness_questionnaire(
    request: Request,
    stress: int = Form(...),
    mood: int = Form(...),
    anxiety: int = Form(...),
    sleep: int = Form(...),
    energy: int = Form(...),
    work_life_balance: int = Form(...),
    concentration: int = Form(...),
    social_support: int = Form(...),
    work_pressure: int = Form(...),
    overall_wellness: int = Form(...),
    db: Session = Depends(get_db)
):

    user = user_from_session(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    answers = [
        stress,
        mood,
        anxiety,
        sleep,
        energy,
        work_life_balance,
        concentration,
        social_support,
        work_pressure,
        overall_wellness
    ]

    if any(answer < 1 or answer > 5 for answer in answers):
        return RedirectResponse(
            "/wellness/questionnaire?error=invalid",
            status_code=303
        )

    try:

        questionnaire = models.WellnessQuestionnaire(
            username=user.username,
            stress=stress,
            mood=mood,
            anxiety=anxiety,
            sleep=sleep,
            energy=energy,
            work_life_balance=work_life_balance,
            concentration=concentration,
            social_support=social_support,
            work_pressure=work_pressure,
            overall_wellness=overall_wellness
        )

        db.add(questionnaire)
        db.flush()

        generate_wellness_notifications(questionnaire, db)

        db.commit()

    except Exception as e:
        db.rollback()
        print("WELLNESS QUESTIONNAIRE ERROR:", repr(e), flush=True)

        return RedirectResponse(
            "/wellness/questionnaire?error=save",
            status_code=303
        )

    return RedirectResponse(
        "/wellness/questionnaire?success=1",
        status_code=303
    )


@app.get("/wellness/results")
def wellness_results(
    request: Request,
    db: Session = Depends(get_db)
):

    user = user_from_session(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    questionnaire = (
        db.query(models.WellnessQuestionnaire)
        .filter(models.WellnessQuestionnaire.username == user.username)
        .order_by(models.WellnessQuestionnaire.submitted_at.desc())
        .first()
    )

    score, level = (
        calculate_wellness_score(questionnaire)
        if questionnaire else (None, None)
    )

    requests_list = (
        db.query(models.SessionRequest)
        .filter(models.SessionRequest.username == user.username)
        .order_by(models.SessionRequest.requested_at.desc())
        .all()
    )

    return render(
        request,
        "wellness_results.html",
        {
            "user": user,
            "questionnaire": questionnaire,
            "wellness_score": score,
            "wellness_level": level,
            "session_requests": requests_list
        }
    )


# ADMIN PAGES

@app.get("/admin/dashboard")
def admin_dashboard(
    request: Request,
    db: Session = Depends(get_db)
):

    if not request.session.get("admin"):
        return RedirectResponse("/login", status_code=303)

    return render(
        request,
        "admin_dashboard.html",
        {
            "total_users": db.query(models.User).count(),
            "total_mentors": db.query(models.Mentor).count()
        }
    )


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
        {
            "users": users,
            "success": request.query_params.get("success"),
            "error": request.query_params.get("error")
        }
    )


@app.post("/admin/users/delete/{username}")
def admin_delete_user(
    username: str,
    request: Request,
    db: Session = Depends(get_db)
):

    if not request.session.get("admin"):
        return RedirectResponse("/login", status_code=303)

    user = db.get(models.User, username)

    if not user:
        return RedirectResponse(
            "/admin/users?error=not_found",
            status_code=303
        )

    try:

        db.query(models.MentorResponse).filter(
            models.MentorResponse.username == username
        ).delete(synchronize_session=False)

        user_requests = (
            db.query(models.SessionRequest.request_id)
            .filter(models.SessionRequest.username == username)
            .subquery()
        )

        db.query(models.MentorResponse).filter(
            models.MentorResponse.request_id.in_(user_requests)
        ).delete(synchronize_session=False)

        db.query(models.SessionRequest).filter(
            models.SessionRequest.username == username
        ).delete(synchronize_session=False)

        db.query(models.WellnessProgress).filter(
            models.WellnessProgress.username == username
        ).delete(synchronize_session=False)

        db.query(models.WellnessQuestionnaire).filter(
            models.WellnessQuestionnaire.username == username
        ).delete(synchronize_session=False)

        db.query(models.Suggestion).filter(
            models.Suggestion.username == username
        ).delete(synchronize_session=False)

        db.query(models.Notification).filter(
            models.Notification.username == username
        ).delete(synchronize_session=False)

        db.query(models.Login).filter(
            models.Login.username == username
        ).delete(synchronize_session=False)

        db.query(models.Prediction).filter(
            models.Prediction.username == username
        ).delete(synchronize_session=False)

        db.delete(user)
        db.commit()

    except Exception as e:
        db.rollback()
        print("ADMIN DELETE USER ERROR:", repr(e), flush=True)

        return RedirectResponse(
            "/admin/users?error=delete",
            status_code=303
        )

    return RedirectResponse(
        "/admin/users?success=deleted",
        status_code=303
    )


@app.get("/admin/mentors")
def admin_mentors(
    request: Request,
    db: Session = Depends(get_db)
):

    if not request.session.get("admin"):
        return RedirectResponse("/login", status_code=303)

    mentors = (
        db.query(models.Mentor)
        .order_by(models.Mentor.mentor_id.asc())
        .all()
    )

    return render(
        request,
        "admin_mentors.html",
        {
            "mentors": mentors,
            "success": request.query_params.get("success"),
            "error": request.query_params.get("error")
        }
    )


@app.post("/admin/mentors/delete/{mentor_id}")
def admin_delete_mentor(
    mentor_id: int,
    request: Request,
    db: Session = Depends(get_db)
):

    if not request.session.get("admin"):
        return RedirectResponse("/login", status_code=303)

    mentor = db.get(models.Mentor, mentor_id)

    if not mentor:
        return RedirectResponse(
            "/admin/mentors?error=not_found",
            status_code=303
        )

    try:

        requests_list = (
            db.query(models.SessionRequest)
            .filter(models.SessionRequest.mentor_id == mentor_id)
            .all()
        )

        request_ids = [
            item.request_id
            for item in requests_list
        ]

        if request_ids:
            db.query(models.MentorResponse).filter(
                models.MentorResponse.request_id.in_(request_ids)
            ).delete(synchronize_session=False)

        db.query(models.SessionRequest).filter(
            models.SessionRequest.mentor_id == mentor_id
        ).delete(synchronize_session=False)

        db.delete(mentor)
        db.commit()

    except Exception as e:
        db.rollback()
        print("ADMIN DELETE MENTOR ERROR:", repr(e), flush=True)

        return RedirectResponse(
            "/admin/mentors?error=delete",
            status_code=303
        )

    return RedirectResponse(
        "/admin/mentors?success=deleted",
        status_code=303
    )


@app.get("/mentor/dashboard")
def mentor_dashboard(
    request: Request,
    db: Session = Depends(get_db)
):
    mentor = mentor_from_session(request, db)

    if not mentor:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)

    # Get mentor availability records
    availability = (
        db.query(models.MentorAvailability)
        .filter(
            models.MentorAvailability.mentor_id == mentor.mentor_id
        )
        .order_by(models.MentorAvailability.id)
        .all()
    )

    # Count all session requests received by this mentor
    request_count = (
        db.query(models.SessionRequest)
        .filter(
            models.SessionRequest.mentor_id == mentor.mentor_id
        )
        .count()
    )

    # Count responses submitted by this mentor
    responded_count = (
        db.query(models.MentorResponse)
        .filter(
            models.MentorResponse.mentor_id == mentor.mentor_id
        )
        .count()
    )

    # Count available schedules
    availability_status = len(availability)

    return render(
        request,
        "mentor_dashboard.html",
        {
            "mentor": mentor,
            "availability": availability,
            "profile_count": 1,
            "request_count": request_count,
            "responded_count": responded_count,
            "availability_status": availability_status
        }
    )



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
            "error": request.query_params.get("error")
        }
    )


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
            "roles": MENTOR_ROLES
        }
    )


@app.post("/mentor/profile/update")
def update_mentor_profile(
    request: Request,
    name: str = Form(""),
    full_name: str = Form(""),
    role: str = Form(...),
    availability: str = Form(...),
    db: Session = Depends(get_db)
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

    except Exception as e:
        db.rollback()
        print("MENTOR PROFILE UPDATE ERROR:", repr(e), flush=True)

        return RedirectResponse(
            "/mentor/edit-profile?error=save",
            status_code=303
        )

    return RedirectResponse(
        "/mentor/edit-profile?success=1",
        status_code=303
    )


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


# MENTOR AVAILABILITY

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
        .filter(models.MentorAvailability.mentor_id == mentor.mentor_id)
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
            "success": request.query_params.get("success")
        }
    )


# ==========================================
# MENTOR AVAILABILITY
# ==========================================

@app.get("/mentor/availability")
def mentor_availability_page(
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
        "mentor_availability.html",
        {
            "mentor": mentor,
            "availability": availability,
            "error": request.query_params.get("error"),
            "success": request.query_params.get("success"),
            "updated": request.query_params.get("updated")
        }
    )


# ADD NEW AVAILABILITY
@app.post("/mentor/availability")
def save_mentor_availability(
    request: Request,
    day: str = Form(...),
    start_time: str = Form(...),
    end_time: str = Form(...),
    session_duration: int = Form(...),
    db: Session = Depends(get_db)
):
    mentor = mentor_from_session(request, db)

    if not mentor:
        request.session.clear()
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

        actual_duration = int(
            (end - start).total_seconds() / 60
        )

        if actual_duration != session_duration:
            return RedirectResponse(
                "/mentor/availability?error=duration",
                status_code=303
            )

    except ValueError:
        return RedirectResponse(
            "/mentor/availability?error=time",
            status_code=303
        )

    try:
        new_availability = models.MentorAvailability(
            mentor_id=mentor.mentor_id,
            day=day,
            start_time=start_time,
            end_time=end_time,
            session_duration=session_duration
        )

        db.add(new_availability)
        db.commit()

    except Exception as e:
        db.rollback()
        print("MENTOR AVAILABILITY ERROR:", repr(e), flush=True)

        return RedirectResponse(
            "/mentor/availability?error=save",
            status_code=303
        )

    return RedirectResponse(
        "/mentor/availability?success=1",
        status_code=303
    )


# UPDATE EXISTING AVAILABILITY
@app.post("/mentor/availability/update")
def update_mentor_availability(
    request: Request,
    availability_id: int = Form(...),
    day: str = Form(...),
    start_time: str = Form(...),
    end_time: str = Form(...),
    session_duration: int = Form(...),
    db: Session = Depends(get_db)
):
    mentor = mentor_from_session(request, db)

    if not mentor:
        request.session.clear()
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

        actual_duration = int(
            (end - start).total_seconds() / 60
        )

        if actual_duration != session_duration:
            return RedirectResponse(
                "/mentor/availability?error=duration",
                status_code=303
            )

    except ValueError:
        return RedirectResponse(
            "/mentor/availability?error=time",
            status_code=303
        )

    try:
        # Get the selected record belonging to this mentor
        availability = (
            db.query(models.MentorAvailability)
            .filter(
                models.MentorAvailability.id == availability_id,
                models.MentorAvailability.mentor_id == mentor.mentor_id
            )
            .first()
        )

        if not availability:
            return RedirectResponse(
                "/mentor/availability?error=not_found",
                status_code=303
            )

        # Update the existing record
        availability.day = day
        availability.start_time = start_time
        availability.end_time = end_time
        availability.session_duration = session_duration

        db.commit()

    except Exception as e:
        db.rollback()
        print("MENTOR AVAILABILITY UPDATE ERROR:", repr(e), flush=True)

        return RedirectResponse(
            "/mentor/availability?error=save",
            status_code=303
        )

    return RedirectResponse(
        "/mentor/availability?updated=1",
        status_code=303
    )


# ==========================================
# MENTOR REQUESTS AND QUESTIONNAIRES
# ==========================================

@app.get("/mentor/requests")
def mentor_view_requests(
    request: Request,
    db: Session = Depends(get_db)
):
    mentor = mentor_from_session(request, db)

    if not mentor:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)

    items = (
        db.query(models.SessionRequest)
        .filter(
            models.SessionRequest.mentor_id == mentor.mentor_id
        )
        .order_by(
            models.SessionRequest.requested_at.desc()
        )
        .all()
    )

    return render(
        request,
        "mentor_view_requests.html",
        {
            "request": request,
            "mentor": mentor,
            "requests_list": items
        }
    )


@app.get("/mentor/questionnaires")
def mentor_view_questionnaires(
    request: Request,
    db: Session = Depends(get_db)
):

    mentor = mentor_from_session(request, db)

    if not mentor:
        return RedirectResponse("/login", status_code=303)

    accepted = (
        db.query(models.SessionRequest.username)
        .filter(
            models.SessionRequest.mentor_id == mentor.mentor_id,
            models.SessionRequest.status == "Accepted"
        )
        .distinct()
        .subquery()
    )

    questionnaires = (
        db.query(models.WellnessQuestionnaire)
        .filter(
            models.WellnessQuestionnaire.username.in_(
                db.query(accepted.c.username)
            )
        )
        .order_by(models.WellnessQuestionnaire.submitted_at.desc())
        .all()
    )

    return render(
        request,
        "mentor_view_questionnaires.html",
        {
            "request": request,
            "mentor": mentor,
            "questionnaires": questionnaires
        }
    )


@app.post("/mentor/requests/{request_id}/accept")
def mentor_accept_request(
    request_id: int,
    request: Request,
    db: Session = Depends(get_db)
):

    mentor = mentor_from_session(request, db)

    if not mentor:
        return RedirectResponse("/login", status_code=303)

    item = (
        db.query(models.SessionRequest)
        .filter(
            models.SessionRequest.request_id == request_id,
            models.SessionRequest.mentor_id == mentor.mentor_id
        )
        .first()
    )

    if not item:
        return RedirectResponse("/mentor/requests", status_code=303)

    item.status = "Accepted"

    try:
        db.commit()

    except Exception as e:
        db.rollback()
        print("ACCEPT REQUEST ERROR:", repr(e), flush=True)

    return RedirectResponse(
        "/mentor/requests",
        status_code=303
    )


@app.post("/mentor/requests/{request_id}/reject")
def mentor_reject_request(
    request_id: int,
    request: Request,
    db: Session = Depends(get_db)
):

    mentor = mentor_from_session(request, db)

    if not mentor:
        return RedirectResponse("/login", status_code=303)

    item = (
        db.query(models.SessionRequest)
        .filter(
            models.SessionRequest.request_id == request_id,
            models.SessionRequest.mentor_id == mentor.mentor_id
        )
        .first()
    )

    if not item:
        return RedirectResponse("/mentor/requests", status_code=303)

    item.status = "Rejected"

    try:
        db.commit()

    except Exception as e:
        db.rollback()
        print("REJECT REQUEST ERROR:", repr(e), flush=True)

    return RedirectResponse(
        "/mentor/requests",
        status_code=303
    )


# MENTOR RESPONSES

@app.get("/mentor/responses")
def mentor_responses(
    request: Request,
    db: Session = Depends(get_db)
):

    mentor = mentor_from_session(request, db)

    if not mentor:
        return RedirectResponse("/login", status_code=303)

    items = (
        db.query(models.SessionRequest)
        .filter(
            models.SessionRequest.mentor_id == mentor.mentor_id,
            models.SessionRequest.status == "Accepted"
        )
        .order_by(models.SessionRequest.requested_at.desc())
        .all()
    )

    return render(
        request,
        "session_response.html",
        {
            "mentor": mentor,
            "requests_list": items,
            "success": request.query_params.get("success"),
            "error": request.query_params.get("error")
        }
    )


@app.post("/mentor/responses/{request_id}")
def save_mentor_response(
    request_id: int,
    request: Request,
    response_text: str = Form(...),
    db: Session = Depends(get_db)
):

    mentor = mentor_from_session(request, db)

    if not mentor:
        return RedirectResponse("/login", status_code=303)

    item = (
        db.query(models.SessionRequest)
        .filter(
            models.SessionRequest.request_id == request_id,
            models.SessionRequest.mentor_id == mentor.mentor_id,
            models.SessionRequest.status == "Accepted"
        )
        .first()
    )

    if not item:
        return RedirectResponse("/mentor/responses", status_code=303)

    response_text = response_text.strip()

    if not response_text:
        return RedirectResponse(
            "/mentor/responses?error=empty",
            status_code=303
        )

    existing = (
        db.query(models.MentorResponse)
        .filter(
            models.MentorResponse.request_id == request_id,
            models.MentorResponse.mentor_id == mentor.mentor_id
        )
        .first()
    )

    try:

        if existing:
            existing.response_text = response_text
            existing.responded_at = datetime.now()

        else:
            db.add(
                models.MentorResponse(
                    request_id=request_id,
                    mentor_id=mentor.mentor_id,
                    username=item.username,
                    response_text=response_text
                )
            )

        db.commit()

    except Exception as e:
        db.rollback()
        print("MENTOR RESPONSE ERROR:", repr(e), flush=True)

        return RedirectResponse(
            "/mentor/responses?error=save",
            status_code=303
        )

    return RedirectResponse(
        "/mentor/responses?success=1",
        status_code=303
    )


# USER PROFILE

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
            "updated": request.query_params.get("updated")
        }
    )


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
            "error": request.query_params.get("error")
        }
    )


@app.post("/profile/update")
def update_profile(
    request: Request,
    firstname: str = Form(...),
    lastname: str = Form(...),
    email: str = Form(...),
    gender: str = Form(...),
    mobile_no: str = Form(...),
    password: str = Form(""),
    db: Session = Depends(get_db)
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

    duplicate = (
        db.query(models.User)
        .filter(
            models.User.email == email,
            models.User.username != user.username
        )
        .first()
    )

    if duplicate:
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

    except Exception as e:
        db.rollback()
        print("USER PROFILE UPDATE ERROR:", repr(e), flush=True)

        return RedirectResponse(
            "/profile/edit?error=update",
            status_code=303
        )

    return RedirectResponse(
        "/profile/view?updated=1",
        status_code=303
    )



# ==========================================
# USER SUGGESTIONS
# ==========================================

@app.get("/suggestions")
def suggestions_page(
    request: Request,
    db: Session = Depends(get_db)
):
    user = user_from_session(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    suggestions = (
        db.query(models.Suggestion)
        .filter(
            models.Suggestion.username == user.username
        )
        .order_by(
            models.Suggestion.created_at.desc()
        )
        .all()
    )

    return render(
        request,
        "suggestions.html",
        {
            "user": user,
            "suggestions": suggestions
        }
    )


# USER NOTIFICATIONS

@app.get("/notifications")
def notifications_page(
    request: Request,
    db: Session = Depends(get_db)
):

    user = user_from_session(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    notifications = (
        db.query(models.Notification)
        .filter(
            models.Notification.username == user.username
        )
        .order_by(
            models.Notification.created_at.desc()
        )
        .all()
    )

    unread_count = sum(
        1
        for notification in notifications
        if not notification.is_read
    )

    return render(
        request,
        "notifications.html",
        {
            "user": user,
            "notifications": notifications,
            "unread_count": unread_count
        }
    )


@app.post("/notifications/mark-read/{notification_id}")
def mark_notification_read(
    notification_id: int,
    request: Request,
    db: Session = Depends(get_db)
):

    user = user_from_session(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    notification = (
        db.query(models.Notification)
        .filter(
            models.Notification.notification_id == notification_id,
            models.Notification.username == user.username
        )
        .first()
    )

    if notification:
        notification.is_read = True
        db.commit()

    return RedirectResponse(
        "/notifications",
        status_code=303
    )
