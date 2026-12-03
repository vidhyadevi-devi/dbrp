
from sqlalchemy import (Boolean,Column,DateTime,Float,ForeignKey,Integer,String,Text,func,
)
from sqlalchemy.orm import relationship

from database import Base


# ==========================================
# USER TABLE
# ==========================================

class User(Base):
    __tablename__ = "reg_table"

    username = Column(
        String(50),
        primary_key=True,
        index=True
    )

    firstname = Column(String(100), nullable=False)
    lastname = Column(String(100), nullable=False)
    password = Column(String(255), nullable=False)
    gender = Column(Boolean, nullable=False)
    email = Column(String(255), unique=True, nullable=False, index=True)
    mobile_no = Column(String(20), nullable=False)

    login = relationship(
        "Login",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan"
    )

    predictions = relationship(
        "Prediction",
        back_populates="user",
        cascade="all, delete-orphan"
    )

    session_requests = relationship(
        "SessionRequest",
        back_populates="user",
        cascade="all, delete-orphan"
    )


# ==========================================
# USER LOGIN TABLE
# ==========================================

class Login(Base):
    __tablename__ = "login_table"

    username = Column(
        String(50),
        ForeignKey("reg_table.username", ondelete="CASCADE"),
        primary_key=True
    )

    password = Column(String(255), nullable=False)

    user = relationship(
        "User",
        back_populates="login"
    )


# ==========================================
# BURNOUT PREDICTION TABLE
# ==========================================

class Prediction(Base):
    __tablename__ = "burnout_predictions"

    id = Column(
        Integer,
        primary_key=True,
        autoincrement=True
    )

    username = Column(
        String(50),
        ForeignKey("reg_table.username", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    day_type = Column(String(20), nullable=False)
    work_hours = Column(Float, nullable=False)
    screen_time = Column(Float, nullable=False)
    meetings = Column(Integer, nullable=False)
    breaks = Column(Integer, nullable=False)
    after_hours_work = Column(Float, nullable=False)
    sleep_hours = Column(Float, nullable=False)
    task_completion = Column(Float, nullable=False)
    risk_level = Column(String(30), nullable=False)

    user = relationship(
        "User",
        back_populates="predictions"
    )


# ==========================================
# MENTOR TABLE (ACCOUNT + PROFILE)
# ==========================================

class Mentor(Base):
    __tablename__ = "mentor_table"

    mentor_id = Column(
        Integer,
        primary_key=True,
        autoincrement=True
    )

    # Mentor login details
    username = Column(
        String(50),
        nullable=False,
        unique=True,
        index=True
    )

    password = Column(String(255), nullable=False)

    # Mentor profile details
    name = Column(String(150), nullable=False)
    role = Column(String(100), nullable=False)
    availability = Column(Text, nullable=False)

    availabilities = relationship(
        "MentorAvailability",
        back_populates="mentor",
        cascade="all, delete-orphan"
    )

    session_requests = relationship(
        "SessionRequest",
        back_populates="mentor",
        cascade="all, delete-orphan"
    )


# ==========================================
# MENTOR AVAILABILITY TABLE
# ==========================================

class MentorAvailability(Base):
    __tablename__ = "mentor_availability"

    id = Column(
        Integer,
        primary_key=True,
        autoincrement=True
    )

    mentor_id = Column(
        Integer,
        ForeignKey("mentor_table.mentor_id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    day = Column(String(20), nullable=False)
    start_time = Column(String(10), nullable=False)
    end_time = Column(String(10), nullable=False)
    session_duration = Column(Integer, nullable=False)

    mentor = relationship(
        "Mentor",
        back_populates="availabilities"
    )


# ==========================================
# SESSION REQUEST TABLE
# ==========================================

class SessionRequest(Base):
    __tablename__ = "session_requests_table"

    request_id = Column(
        Integer,
        primary_key=True,
        autoincrement=True
    )

    username = Column(
        String(50),
        ForeignKey("reg_table.username", ondelete="CASCADE"),
        nullable=False
    )

    mentor_id = Column(
        Integer,
        ForeignKey("mentor_table.mentor_id", ondelete="CASCADE"),
        nullable=False
    )

    message = Column(Text, nullable=True)

    status = Column(
        String(30),
        nullable=False,
        default="Pending"
    )

    requested_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    user = relationship(
        "User",
        back_populates="session_requests"
    )

    mentor = relationship(
        "Mentor",
        back_populates="session_requests"
    )
