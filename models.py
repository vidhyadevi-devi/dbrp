from sqlalchemy import Column, String, Boolean, ForeignKey, Integer, Float
from sqlalchemy.orm import relationship
from database import Base



class User(Base):
    __tablename__ = "reg_table"

    username = Column(String(100), primary_key=True)
    firstname = Column(String(100), nullable=False)
    lastname = Column(String(100), nullable=False)
    password = Column(String(255), nullable=False)
    gender = Column(Boolean, nullable=False)
    email = Column(String(150), unique=True, nullable=False)
    mobile_no = Column(String(15), nullable=False)

    login = relationship(
        "Login",
        back_populates="user",
        uselist=False
    )



class Login(Base):
    __tablename__ = "login_table"

    username = Column(
        String(100),
        ForeignKey("reg_table.username"),
        primary_key=True
    )

    password = Column(String(255), nullable=False)

    user = relationship(
        "User",
        back_populates="login"
    )



class Prediction(Base):
    __tablename__ = "burnout_predictions"

    id = Column(Integer, primary_key=True, index=True)

    username = Column(
        String(100),
        ForeignKey("reg_table.username"),
        nullable=False
    )

    day_type = Column(String(20), nullable=False)
    work_hours = Column(Float, nullable=False)
    screen_time = Column(Float, nullable=False)
    meetings = Column(Integer, nullable=False)
    breaks = Column(Integer, nullable=False)
    after_hours_work = Column(Float, nullable=False)
    sleep_hours = Column(Float, nullable=False)
    task_completion = Column(Float, nullable=False)
    risk_level = Column(String(20), nullable=False)

    

    user = relationship("User")