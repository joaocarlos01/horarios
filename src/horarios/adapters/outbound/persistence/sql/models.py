"""Modelos ORM (SQLAlchemy 2.0) — espelham ``db/schema.sql``.

Fonte única do esquema para a aplicação. ``Base.metadata.create_all`` cria as tabelas (usado
nos testes com SQLite); em produção usa-se MySQL via ``db/schema.sql`` ou o mesmo create_all.
Os ids do domínio (ex.: ``Room.id == "SI2"``) são guardados na coluna ``code``; a PK ``id`` é
interna à BD.
"""

from __future__ import annotations

from datetime import date, datetime, time

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, Time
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


class LectureType(Base):
    """Tipologia de horas (T, TP, P, PL). Tabela de referência **global** (não por problema)."""

    __tablename__ = "lecture_types"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True)
    name: Mapped[str] = mapped_column(String(60))


class Problem(Base):
    __tablename__ = "problems"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(String(255), default=None)
    semester_start: Mapped[date | None] = mapped_column(Date, default=None)  # início do semestre
    ignore_holidays: Mapped[bool] = mapped_column(Boolean, default=True)  # feriados contam ou não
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
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    category: Mapped[str | None] = mapped_column(String(20), default=None)  # quadro | contratado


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
    weekly_minutes: Mapped[int] = mapped_column(Integer, default=60)
    enrollment: Mapped[int | None] = mapped_column(Integer, default=None)
    online: Mapped[bool] = mapped_column(Boolean, default=False)
    per_turno: Mapped[bool] = mapped_column(Boolean, default=False)
    required_features: Mapped[str] = mapped_column(String(255), default="")


class CourseGroup(Base):
    __tablename__ = "course_groups"

    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True
    )
    group_id: Mapped[int] = mapped_column(
        ForeignKey("student_groups.id", ondelete="CASCADE"), primary_key=True
    )


class CourseBlock(Base):
    __tablename__ = "course_blocks"

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(10))  # T | TP | P | PL
    instructor_id: Mapped[int | None] = mapped_column(
        ForeignKey("instructors.id", ondelete="SET NULL"), default=None
    )
    online: Mapped[bool] = mapped_column(Boolean, default=False)
    session_minutes: Mapped[str] = mapped_column(String(120), default="")  # '120;60'
    required_features: Mapped[str] = mapped_column(String(255), default="")
    num_turnos: Mapped[int] = mapped_column(Integer, default=1)  # 1 = comum; N = desdobrado


class BlockTurno(Base):
    """Docente de cada turno de um bloco desdobrado (um registo por turno, 1-indexado)."""

    __tablename__ = "block_turnos"

    id: Mapped[int] = mapped_column(primary_key=True)
    block_id: Mapped[int] = mapped_column(
        ForeignKey("course_blocks.id", ondelete="CASCADE")
    )
    turno_index: Mapped[int] = mapped_column(Integer)  # 1..num_turnos
    instructor_id: Mapped[int | None] = mapped_column(
        ForeignKey("instructors.id", ondelete="SET NULL"), default=None
    )


class BlockGroup(Base):
    __tablename__ = "block_groups"

    block_id: Mapped[int] = mapped_column(
        ForeignKey("course_blocks.id", ondelete="CASCADE"), primary_key=True
    )
    group_id: Mapped[int] = mapped_column(
        ForeignKey("student_groups.id", ondelete="CASCADE"), primary_key=True
    )


class ShiftWindowRow(Base):
    __tablename__ = "shift_windows"

    id: Mapped[int] = mapped_column(primary_key=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id", ondelete="CASCADE"))
    shift: Mapped[str] = mapped_column(String(20))
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)


class ProgrammeOnlineDayRow(Base):
    __tablename__ = "programme_online_days"

    id: Mapped[int] = mapped_column(primary_key=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id", ondelete="CASCADE"))
    programme: Mapped[str] = mapped_column(String(40))
    day_of_week: Mapped[int] = mapped_column(Integer)


class Programme(Base):
    """Curso (ex.: INF, MIA): entidade de configuração com a sua duração em anos."""

    __tablename__ = "programmes"

    id: Mapped[int] = mapped_column(primary_key=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id", ondelete="CASCADE"))
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(150))
    years: Mapped[int] = mapped_column(Integer, default=3)
    max_daily_minutes: Mapped[int | None] = mapped_column(Integer, default=None)  # limite h/dia


class ProgrammeYear(Base):
    """Configuração de um ano de um curso: regime, sábado e turnos."""

    __tablename__ = "programme_years"

    id: Mapped[int] = mapped_column(primary_key=True)
    programme_id: Mapped[int] = mapped_column(ForeignKey("programmes.id", ondelete="CASCADE"))
    year: Mapped[int] = mapped_column(Integer)
    period: Mapped[str] = mapped_column(String(20), default="diurno")
    saturday: Mapped[bool] = mapped_column(Boolean, default=False)
    num_turnos: Mapped[int] = mapped_column(Integer, default=1)
    turno_size: Mapped[int] = mapped_column(Integer, default=30)
    semanas_letivas: Mapped[int] = mapped_column(Integer, default=13)  # semanas do semestre


class AcademicBreak(Base):
    """Interrupção letiva (férias, feriado prolongado) — intervalo de datas da instância."""

    __tablename__ = "academic_breaks"

    id: Mapped[int] = mapped_column(primary_key=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id", ondelete="CASCADE"))
    label: Mapped[str] = mapped_column(String(80))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)


class Timetable(Base):
    """Versão de um horário. As versões formam uma árvore via ``parent_id`` (ramos/cenários)."""

    __tablename__ = "timetables"

    id: Mapped[int] = mapped_column(primary_key=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id", ondelete="CASCADE"))
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("timetables.id", ondelete="SET NULL"), default=None
    )
    name: Mapped[str | None] = mapped_column(String(150), default=None)
    kind: Mapped[str] = mapped_column(String(20), default="generated")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    hard_violations: Mapped[int | None] = mapped_column(Integer, default=None)
    soft_penalty: Mapped[float | None] = mapped_column(default=None)
    placed: Mapped[int | None] = mapped_column(Integer, default=None)
    total_events: Mapped[int | None] = mapped_column(Integer, default=None)
    observacoes: Mapped[str | None] = mapped_column(Text, default=None)


class Assignment(Base):
    """Colocação persistida: espelha o ``Assignment`` do domínio (event_id + slot + sala)."""

    __tablename__ = "assignments"

    id: Mapped[int] = mapped_column(primary_key=True)
    timetable_id: Mapped[int] = mapped_column(ForeignKey("timetables.id", ondelete="CASCADE"))
    event_id: Mapped[str] = mapped_column(String(80))
    room_id: Mapped[str] = mapped_column(String(40))
    day_of_week: Mapped[int] = mapped_column(Integer)
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)


class ScenarioChangeRow(Base):
    """Alteração de um cenário: torna uma sala/docente indisponível num intervalo de um dia."""

    __tablename__ = "scenario_changes"

    id: Mapped[int] = mapped_column(primary_key=True)
    timetable_id: Mapped[int] = mapped_column(ForeignKey("timetables.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(30))
    target_code: Mapped[str] = mapped_column(String(40))
    day_of_week: Mapped[int] = mapped_column(Integer)
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
