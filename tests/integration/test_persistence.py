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
                weekly_sessions=2,
                session_minutes=90,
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
    assert course.session_minutes == 90
    assert course.required_features == frozenset({"computadores"})

    # eventos derivados das disciplinas (weekly_sessions=2)
    assert len(loaded.events) == 2


def test_list_and_missing(repo: SqlProblemRepository) -> None:
    pid = repo.save("P1", _problem())
    assert repo.list_problems() == [(pid, "P1")]
    with pytest.raises(LookupError):
        repo.load(999)
