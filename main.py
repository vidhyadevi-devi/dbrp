
import os
from pathlib import Path

import joblib

from fastapi import FastAPI, Form, Request, Depends
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

import models
from database import Base, engine, get_db


ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "Admin@123"

MENTOR_USERNAME = "mentor"
MENTOR_PASSWORD = "Mentor@123"


MODEL_PATH = Path(__file__).resolve().parent / "burnout_model.pkl"
model = joblib.load(MODEL_PATH)



app = FastAPI(title="Developer Burnout Risk Predictor")

app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv(
        "SESSION_SECRET",
        "college-project-secret-key"
    )
)

app.mount(
    "/static",
    StaticFiles(directory="static"),
    name="static"
)

templates = Jinja2Templates(directory="templates")

Base.metadata.create_all(bind=engine)



def current_user(request: Request, db: Session):
    username = request.session.get("username")

    if not username:
        return None

    return db.get(models.User, username)



@app.get("/")
def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html"
    )



@app.get("/register")
def register_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="register.html",
        context={"error": None}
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

    if not all([username, firstname, lastname, email, mobile_no]):
        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={"error": "Please fill in all fields."},
            status_code=400
        )

    if len(password) < 8:
        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={
                "error": "Password must contain at least 8 characters."
            },
            status_code=400
        )

    if gender not in ("true", "false"):
        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={"error": "Please select a valid gender."},
            status_code=400
        )

    if db.get(models.User, username):
        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={"error": "Username already exists."},
            status_code=400
        )

    existing_email = db.query(models.User).filter_by(
        email=email
    ).first()

    if existing_email:
        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={"error": "Email already registered."},
            status_code=400
        )

    if not mobile_no.isdigit() or not 10 <= len(mobile_no) <= 15:
        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={"error": "Enter a valid mobile number."},
            status_code=400
        )

    # Store password directly
    stored_password = password

    user = models.User(
        username=username,
        firstname=firstname,
        lastname=lastname,
        gender=(gender == "true"),
        email=email,
        mobile_no=mobile_no,
        password=stored_password
    )

    login_record = models.Login(
        username=username,
        password=stored_password
    )

    try:
        db.add(user)
        db.add(login_record)
        db.commit()

    except Exception:
        db.rollback()

        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={
                "error": "Registration failed. Please try again."
            },
            status_code=400
        )

    request.session.clear()
    request.session["username"] = username

    return RedirectResponse(
        url="/dashboard",
        status_code=303
    )



@app.get("/login")
def login_page(request: Request):

    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"error": None}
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
        and password == ADMIN_PASSWORD
    ):

        request.session.clear()
        request.session["admin"] = True

        return RedirectResponse(
            url="/admin/dashboard",
            status_code=303
        )

    
    if (
        username == MENTOR_USERNAME
        and password == MENTOR_PASSWORD
    ):

        request.session.clear()
        request.session["mentor"] = True

        return RedirectResponse(
            url="/mentor/dashboard",
            status_code=303
        )

   
    login_record = db.get(models.Login, username)

    if not login_record or password != login_record.password:

        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={"error": "Wrong username or password."},
            status_code=400
        )

    request.session.clear()
    request.session["username"] = username

    return RedirectResponse(
        url="/dashboard",
        status_code=303
    )



@app.get("/logout")
def logout(request: Request):

    request.session.clear()

    return RedirectResponse(
        url="/",
        status_code=303
    )



@app.get("/dashboard")
def dashboard(
    request: Request,
    db: Session = Depends(get_db)
):

    user = current_user(request, db)

    if not user:
        return RedirectResponse(
            url="/login",
            status_code=303
        )

    history = (
        db.query(models.Prediction)
        .filter(models.Prediction.username == user.username)
        .order_by(models.Prediction.id.desc())
        .all()
    )

    latest = history[0] if history else None

    chart_history = list(reversed(history))

    labels = [f"Entry {p.id}" for p in chart_history]
    work = [p.work_hours for p in chart_history]
    screen = [p.screen_time for p in chart_history]
    sleep = [p.sleep_hours for p in chart_history]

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

    return templates.TemplateResponse(
        request=request,
        name="User_dashboard.html",
        context={
            "user": user,
            "history": history,
            "latest": latest,
            "tip": tip,
            "labels": labels,
            "work": work,
            "screen": screen,
            "sleep": sleep,
            "total": len(history)
        }
    )


@app.get("/predict")
def prediction_form(
    request: Request,
    db: Session = Depends(get_db)
):

    user = current_user(request, db)

    if not user:
        return RedirectResponse(
            url="/login",
            status_code=303
        )

    return templates.TemplateResponse(
        request=request,
        name="pred.html",
        context={"user": user}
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

    user = current_user(request, db)

    if not user:
        return RedirectResponse(
            url="/login",
            status_code=303
        )

    if day_type == "Weekday":
        day_type_value = 0

    elif day_type == "Weekend":
        day_type_value = 1

    else:
        return RedirectResponse(
            url="/predict",
            status_code=303
        )

    input_data = [[
        day_type_value,
        work_hours,
        screen_time_hours,
        meetings_count,
        breaks_taken,
        after_hours_work,
        sleep_hours,
        task_completion_rate
    ]]

    prediction = model.predict(input_data)[0]

    new_prediction = models.Prediction(
        username=user.username,
        day_type=day_type,
        work_hours=work_hours,
        screen_time=screen_time_hours,
        meetings=meetings_count,
        breaks=breaks_taken,
        after_hours_work=after_hours_work,
        sleep_hours=sleep_hours,
        task_completion=task_completion_rate,
        risk_level=str(prediction)
    )

    try:
        db.add(new_prediction)
        db.commit()
        db.refresh(new_prediction)

    except Exception:
        db.rollback()
        raise

    return RedirectResponse(
        url="/prediction-result",
        status_code=303
    )



@app.get("/prediction-result")
def prediction_result(
    request: Request,
    db: Session = Depends(get_db)
):

    user = current_user(request, db)

    if not user:
        return RedirectResponse(
            url="/login",
            status_code=303
        )

    prediction = (
        db.query(models.Prediction)
        .filter(models.Prediction.username == user.username)
        .order_by(models.Prediction.id.desc())
        .first()
    )

    return templates.TemplateResponse(
        request=request,
        name="prediction_result.html",
        context={
            "user": user,
            "prediction": prediction
        }
    )


@app.get("/visualization")
def visualization(
    request: Request,
    db: Session = Depends(get_db)
):

    user = current_user(request, db)

    if not user:
        return RedirectResponse(
            url="/login",
            status_code=303
        )

    history = (
        db.query(models.Prediction)
        .filter(models.Prediction.username == user.username)
        .order_by(models.Prediction.id.asc())
        .all()
    )

    labels = [f"Prediction {p.id}" for p in history]
    work = [p.work_hours for p in history]
    screen = [p.screen_time for p in history]
    sleep = [p.sleep_hours for p in history]
    risks = [p.risk_level for p in history]
    meetings = [p.meetings for p in history]
    breaks = [p.breaks for p in history]

    return templates.TemplateResponse(
        request=request,
        name="visualization.html",
        context={
            "user": user,
            "labels": labels,
            "work": work,
            "screen": screen,
            "sleep": sleep,
            "risks": risks,
            "meetings": meetings,
            "breaks": breaks
        }
    )



@app.get("/admin/dashboard")
def admin_dashboard(request: Request):

    if not request.session.get("admin"):
        return RedirectResponse(
            url="/login",
            status_code=303
        )

    return templates.TemplateResponse(
        request=request,
        name="admin_dashboard.html",
        context={}
    )



@app.get("/admin/logout")
def admin_logout(request: Request):

    request.session.clear()

    return RedirectResponse(
        url="/login",
        status_code=303
    )



@app.get("/admin/users")
def admin_users(
    request: Request,
    db: Session = Depends(get_db)
):

    if not request.session.get("admin"):
        return RedirectResponse(
            url="/login",
            status_code=303
        )

    users = db.query(models.User).order_by(
        models.User.username.asc()
    ).all()

    return templates.TemplateResponse(
        request=request,
        name="admin_users.html",
        context={"users": users}
    )



@app.post("/admin/users/delete/{username}")
def admin_delete_user(
    username: str,
    request: Request,
    db: Session = Depends(get_db)
):

    if not request.session.get("admin"):
        return RedirectResponse(
            url="/login",
            status_code=303
        )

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
        url="/admin/users",
        status_code=303
    )




@app.get("/mentor/dashboard")
def mentor_dashboard(request: Request):

    if not request.session.get("mentor"):
        return RedirectResponse(
            url="/login",
            status_code=303
        )

    return templates.TemplateResponse(
        request=request,
        name="mentor_dashboard.html",
        context={}
    )


# --------------------------------------------------
# MENTOR LOGOUT
# --------------------------------------------------

@app.get("/mentor/logout")
def mentor_logout(request: Request):

    request.session.clear()

    return RedirectResponse(
        url="/",
        status_code=303
    )



@app.get("/profile/view")
def view_profile(
    request: Request,
    db: Session = Depends(get_db)
):

    user = current_user(request, db)

    if not user:
        return RedirectResponse(
            url="/login",
            status_code=303
        )

    return templates.TemplateResponse(
        request=request,
        name="view_profile.html",
        context={
            "user": user,
            "updated": request.query_params.get("updated")
        }
    )


@app.get("/profile/edit")
def edit_profile(
    request: Request,
    db: Session = Depends(get_db)
):

    user = current_user(request, db)

    if not user:
        return RedirectResponse(
            url="/login",
            status_code=303
        )

    return templates.TemplateResponse(
        request=request,
        name="edit_profile.html",
        context={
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

    user = current_user(request, db)

    if not user:
        return RedirectResponse(
            url="/login",
            status_code=303
        )

    firstname = firstname.strip()
    lastname = lastname.strip()
    email = email.strip().lower()
    mobile_no = mobile_no.strip()

    if not firstname or not lastname or not email or not mobile_no:
        return RedirectResponse(
            url="/profile/edit?error=empty",
            status_code=303
        )

    if gender not in ("true", "false"):
        return RedirectResponse(
            url="/profile/edit?error=gender",
            status_code=303
        )

    if not mobile_no.isdigit() or not 10 <= len(mobile_no) <= 15:
        return RedirectResponse(
            url="/profile/edit?error=mobile",
            status_code=303
        )

    if password and len(password) < 8:
        return RedirectResponse(
            url="/profile/edit?error=password",
            status_code=303
        )

    existing_email = db.query(models.User).filter(
        models.User.email == email,
        models.User.username != user.username
    ).first()

    if existing_email:
        return RedirectResponse(
            url="/profile/edit?error=email",
            status_code=303
        )

    login_record = db.get(models.Login, user.username)

    user.firstname = firstname
    user.lastname = lastname
    user.email = email
    user.gender = (gender == "true")
    user.mobile_no = mobile_no

    if password:
        user.password = password

        if login_record:
            login_record.password = password

    try:
        db.commit()

    except Exception:
        db.rollback()

        return RedirectResponse(
            url="/profile/edit?error=update",
            status_code=303
        )

    return RedirectResponse(
        url="/profile/view?updated=1",
        status_code=303
    )
