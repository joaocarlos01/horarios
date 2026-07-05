"""Modelos ORM (SQLAlchemy 2.0) — espelham ``db/schema.sql``.

Fonte única do esquema para a aplicação. ``Base.metadata.create_all`` cria as tabelas (usado
nos testes com SQLite); em produção usa-se MySQL via ``db/schema.sql`` ou o mesmo create_all.
Os ids do domínio (ex.: ``Room.id == "SI2"``) são guardados na coluna ``code``; a PK ``id`` é
interna à BD.
"""

from __future__ import annotations

from datetime import time

from sqlalchemy import Boolean, ForeignKey, Integer, String, Time
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(60), unique=True)
    email: Mapped[str | None] = mapped_column(String(120), unique=True, default=None)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="admin")


class Problem(Base):
    __tablename__ = "problems"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(String(255), default=None)
    # created_at é preenchido pela BD (DEFAULT CURRENT_TIMESTAMP); não gerido pelo ORM.


class Room(Base):
    __tablename__ = "rooms"

    id: Mapped[int] = mapped_column(primary_key=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id", ondelete="CASCADE"))
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(120))
    capacity: Mapped[int] = mapped_column(Integer)
    features: Mapped[str] = mapped_column(String(255), default="")
    is_virtual: Mapped[bool] = mapped_column(Boolean, default=False)


class Instructor(Base):
    __tablename__ = "instructors"

    id: Mapped[int] = mapped_column(primary_key=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id", ondelete="CASCADE"))
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(120))


class InstructorSlot(Base):
    __tablename__ = "instructor_slots"

    id: Mapped[int] = mapped_column(primary_key=True)
    instructor_id: Mapped[int] = mapped_column(ForeignKey("instructors.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(12))  # 'unavailable' | 'preferred'
    day_of_week: Mapped[int] = mapped_column(Integer)
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)


class StudentGroup(Base):
    __tablename__ = "student_groups"

    id: Mapped[int] = mapped_column(primary_key=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id", ondelete="CASCADE"))
    code: Mapped[str] = mapped_column(String(60))
    name: Mapped[str] = mapped_column(String(120))
    programme: Mapped[str | None] = mapped_column(String(40), default=None)
    year: Mapped[int | None] = mapped_column(Integer, default=None)
    turno: Mapped[str | None] = mapped_column(String(10), default=None)
    size: Mapped[int] = mapped_column(Integer)


class Course(Base):
    __tablename__ = "courses"

    id: Mapped[int] = mapped_column(primary_key=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id", ondelete="CASCADE"))
    code: Mapped[str] = mapped_column(String(60))
    name: Mapped[str] = mapped_column(String(150))
    programme: Mapped[str | None] = mapped_column(String(40), default=None)
    year: Mapped[int | None] = mapped_column(Integer, default=None)
    instructor_id: Mapped[int | None] = mapped_column(
        ForeignKey("instructors.id", ondelete="SET NULL"), default=None
    )
    weekly_sessions: Mapped[int] = mapped_column(Integer, default=1)
    session_minutes: Mapped[int] = mapped_column(Integer, default=60)
    online: Mapped[bool] = mapped_column(Boolean, default=False)
    required_features: Mapped[str] = mapped_column(String(255), default="")


class CourseGroup(Base):
    __tablename__ = "course_groups"

    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True
    )
    group_id: Mapped[int] = mapped_column(
        ForeignKey("student_groups.id", ondelete="CASCADE"), primary_key=True
    )


class Timetable(Base):
    __tablename__ = "timetables"

    id: Mapped[int] = mapped_column(primary_key=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id", ondelete="CASCADE"))
    name: Mapped[str | None] = mapped_column(String(150), default=None)
    hard_violations: Mapped[int | None] = mapped_column(Integer, default=None)
    soft_penalty: Mapped[float | None] = mapped_column(default=None)
    placed: Mapped[int | None] = mapped_column(Integer, default=None)
    total_events: Mapped[int | None] = mapped_column(Integer, default=None)


class Assignment(Base):
    __tablename__ = "assignments"

    id: Mapped[int] = mapped_column(primary_key=True)
    timetable_id: Mapped[int] = mapped_column(ForeignKey("timetables.id", ondelete="CASCADE"))
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    session_index: Mapped[int] = mapped_column(Integer)
    room_id: Mapped[int | None] = mapped_column(
        ForeignKey("rooms.id", ondelete="SET NULL"), default=None
    )
    day_of_week: Mapped[int] = mapped_column(Integer)
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
