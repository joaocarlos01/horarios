"""Testes de round-trip da persistência SQL (domínio -> BD -> domínio), com SQLite."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import time

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from horarios.adapters.outbound.persistence.sql.models import Base
from horarios.adapters.outbound.persistence.sql.problem_repository import SqlProblemRepository
from horarios.domain.model import (
    Course,
    Day,
    Event,
    Instructor,
    Problem,
    Room,
    StudentGroup,
    TeachingBlock,
    TimeSlot,
)


@pytest.fixture
def repo() -> Iterator[SqlProblemRepository]:
    engine = create_engine("sqlite://", future=True)
    Base.metadata.create_all(engine)
    yield SqlProblemRepository(sessionmaker(bind=engine, future=True))
    engine.dispose()


def _problem() -> Problem:
    pref = TimeSlot(day=Day.MONDAY, start=time(14, 0), end=time(18, 0))
    unav = TimeSlot(day=Day.FRIDAY, start=time(9, 0), end=time(13, 0))
    return Problem(
        rooms=(
            Room(id="SI2", name="Sala SI2", capacity=30, features=frozenset({"computadores"})),
            Room(id="Teams", name="Online", capacity=999, is_virtual=True),
        ),
        instructors=(
            Instructor(
                id="D001",
                name="Ana Cruz",
                unavailability=frozenset({unav}),
                preferences=frozenset({pref}),
            ),
        ),
        groups=(StudentGroup(id="INF1", name="LEI 1º", size=30),),
        courses=(
            Course(
                id="INF-AED",
                name="Algoritmos",
                programme="INF",
                year=1,
                instructor_id="D001",
                group_ids=("INF1",),
                weekly_minutes=180,
                online=False,
                required_features=frozenset({"computadores"}),
            ),
        ),
        events=(
            Event(id="INF-AED#1", course_id="INF-AED"),
            Event(id="INF-AED#2", course_id="INF-AED"),
        ),
    )


def test_save_and_load_roundtrip(repo: SqlProblemRepository) -> None:
    original = _problem()
    problem_id = repo.save("ESGTS 2025/26", original)
    loaded = repo.load(problem_id)

    assert {r.id for r in loaded.rooms} == {"SI2", "Teams"}
    assert loaded.room("Teams").is_virtual is True
    assert loaded.room("SI2").features == frozenset({"computadores"})

    instructor = loaded.instructor("D001")
    assert instructor.unavailability == original.instructors[0].unavailability
    assert instructor.preferences == original.instructors[0].preferences

    course = loaded.course("INF-AED")
    assert course.instructor_id == "D001"
    assert set(course.group_ids) == {"INF1"}
    assert course.weekly_minutes == 180
    assert course.required_features == frozenset({"computadores"})

    # eventos derivados da carga semanal (180 min -> 2 sessões: 120 + 60)
    assert len(loaded.events) == 2


def test_per_turno_replicates_courses(repo: SqlProblemRepository) -> None:
    problem = Problem(
        rooms=(Room(id="R", name="R", capacity=40),),
        instructors=(Instructor(id="D1", name="Ana"),),
        groups=(
            StudentGroup(id="INF1-TA", name="TA", size=20),
            StudentGroup(id="INF1-TB", name="TB", size=20),
        ),
        courses=(
            Course(
                id="C", name="C", programme="INF", year=1, instructor_id="D1",
                group_ids=("INF1-TA", "INF1-TB"), weekly_minutes=90, per_turno=True,
            ),
        ),
        events=(Event(id="C#1", course_id="C"),),
    )
    pid = repo.save("P", problem)
    loaded = repo.load(pid)

    assert {c.id for c in loaded.courses} == {"C-TA", "C-TB"}
    assert all(len(c.group_ids) == 1 for c in loaded.courses)  # cada um, 1 turno
    assert {e.id for e in loaded.events} == {"C-TA#1", "C-TB#1"}


def test_split_block_derives_consistent_subgroups(repo: SqlProblemRepository) -> None:
    """Um bloco com num_turnos=3 gera os subgrupos GE2§1..§3; a comum expande-se para eles."""
    problem = Problem(
        rooms=(Room(id="R", name="R", capacity=200),),
        instructors=(Instructor(id="D1", name="Ana"),),
        groups=(StudentGroup(id="GE2", name="GE 2º", size=90),),
        courses=(
            Course(
                id="SPLIT",
                name="Prática",
                programme="GE",
                year=2,
                group_ids=("GE2",),
                enrollment=90,
                blocks=(
                    TeachingBlock(
                        kind="TP",
                        instructor_id="D1",
                        session_minutes=(90,),
                        group_ids=("GE2",),
                        num_turnos=3,
                    ),
                ),
            ),
            Course(
                id="COMUM",
                name="Teoria",
                programme="GE",
                year=2,
                instructor_id="D1",
                group_ids=("GE2",),
                weekly_minutes=90,
            ),
        ),
        events=(),
    )
    loaded = repo.load(repo.save("P", problem))

    assert {g.id for g in loaded.groups if "§" in g.id} == {"GE2§1", "GE2§2", "GE2§3"}
    split = loaded.course("SPLIT")
    assert len(split.blocks) == 3
    assert {b.group_ids[0] for b in split.blocks} == {"GE2§1", "GE2§2", "GE2§3"}
    # comum (homogénea) expande a audiência para os subgrupos.
    assert set(loaded.course("COMUM").group_ids) == {"GE2§1", "GE2§2", "GE2§3"}
    # capacidade por turno = enrollment / num_turnos = 90 / 3.
    split_ev = next(e for e in loaded.events if e.course_id == "SPLIT")
    assert loaded.required_capacity(split_ev.id) == 30


def test_list_and_missing(repo: SqlProblemRepository) -> None:
    pid = repo.save("P1", _problem())
    assert repo.list_problems() == [(pid, "P1")]
    with pytest.raises(LookupError):
        repo.load(999)
