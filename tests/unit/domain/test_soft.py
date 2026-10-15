"""Testes das restrições soft (S1–S4) e da função objetivo."""

from __future__ import annotations

from datetime import time

from horarios.domain.constraints import (
    BalanceWorkload,
    InstructorPreference,
    MinimizeIdleGaps,
    RoomSuitability,
)
from horarios.domain.model import (
    Assignment,
    Course,
    Day,
    Event,
    Instructor,
    Problem,
    Room,
    StudentGroup,
    TimeSlot,
    Timetable,
)
from horarios.domain.services.evaluation import soft_penalty


def _slot(h1: int, m1: int, h2: int, m2: int) -> TimeSlot:
    return TimeSlot(day=Day.MONDAY, start=time(h1, m1), end=time(h2, m2))


def test_s1_penalizes_off_preference() -> None:
    pref = _slot(14, 0, 18, 0)
    problem = Problem(
        rooms=(Room(id="r1", name="A", capacity=30),),
        instructors=(Instructor(id="i1", name="Ana", preferences=frozenset({pref})),),
        groups=(StudentGroup(id="g1", name="T1", size=20),),
        courses=(Course(id="c1", name="C1", programme="P", instructor_id="i1", group_ids=("g1",)),),
        events=(Event(id="e1", course_id="c1"),),
    )
    off = Timetable(assignments=(Assignment(event_id="e1", slot=_slot(9, 0, 10, 0), room_id="r1"),))
    on = Timetable(assignments=(Assignment(event_id="e1", slot=_slot(15, 0, 16, 0), room_id="r1"),))
    assert len(InstructorPreference().evaluate(off, problem)) == 1
    assert InstructorPreference().evaluate(on, problem) == []


def _two_session_problem() -> Problem:
    return Problem(
        rooms=(Room(id="r1", name="A", capacity=30), Room(id="r2", name="B", capacity=30)),
        instructors=(Instructor(id="i1", name="Ana"), Instructor(id="i2", name="Rui")),
        groups=(StudentGroup(id="g1", name="T1", size=20),),
        courses=(
            Course(id="c1", name="C1", programme="P", instructor_id="i1", group_ids=("g1",)),
            Course(id="c2", name="C2", programme="P", instructor_id="i2", group_ids=("g1",)),
        ),
        events=(Event(id="e1", course_id="c1"), Event(id="e2", course_id="c2")),
    )


def test_s2_penalizes_idle_gap() -> None:
    problem = _two_session_problem()
    with_gap = Timetable(
        assignments=(
            Assignment(event_id="e1", slot=_slot(9, 0, 10, 0), room_id="r1"),
            Assignment(event_id="e2", slot=_slot(11, 0, 12, 0), room_id="r2"),
        )
    )
    back_to_back = Timetable(
        assignments=(
            Assignment(event_id="e1", slot=_slot(9, 0, 10, 0), room_id="r1"),
            Assignment(event_id="e2", slot=_slot(10, 0, 11, 0), room_id="r2"),
        )
    )
    violations = MinimizeIdleGaps().evaluate(with_gap, problem)
    assert len(violations) == 1
    assert violations[0].penalty == 1.0  # 60 min = 1h
    assert MinimizeIdleGaps().evaluate(back_to_back, problem) == []


def _limited_problem(limit: int | None) -> Problem:
    return Problem(
        rooms=(Room(id="r1", name="A", capacity=30),),
        instructors=(Instructor(id="i1", name="Ana"),),
        groups=(StudentGroup(id="g1", name="T1", size=20),),
        courses=(Course(id="c1", name="C1", programme="P", instructor_id="i1", group_ids=("g1",)),),
        events=(Event(id="e1", course_id="c1"),),
        daily_limits=(("P", limit),) if limit is not None else (),
    )


def test_s3_penalizes_day_over_configured_limit() -> None:
    heavy = Timetable(
        assignments=(Assignment(event_id="e1", slot=_slot(8, 0, 17, 0), room_id="r1"),)
    )
    violations = BalanceWorkload().evaluate(heavy, _limited_problem(480))
    assert len(violations) == 1
    assert violations[0].penalty == 1.0  # 540 - 480 = 60 min excesso


def test_s3_no_penalty_without_configured_limit() -> None:
    heavy = Timetable(
        assignments=(Assignment(event_id="e1", slot=_slot(8, 0, 17, 0), room_id="r1"),)
    )
    assert BalanceWorkload().evaluate(heavy, _limited_problem(None)) == []


def test_s4_penalizes_missing_features() -> None:
    problem = Problem(
        rooms=(
            Room(id="plain", name="Sala", capacity=30),
            Room(id="lab", name="Lab", capacity=30, features=frozenset({"computadores"})),
        ),
        instructors=(Instructor(id="i1", name="Ana"),),
        groups=(StudentGroup(id="g1", name="T1", size=20),),
        courses=(
            Course(
                id="c1",
                name="C1",
                programme="P",
                instructor_id="i1",
                group_ids=("g1",),
                required_features=frozenset({"computadores"}),
            ),
        ),
        events=(Event(id="e1", course_id="c1"),),
    )
    bad = Timetable(
        assignments=(Assignment(event_id="e1", slot=_slot(9, 0, 10, 0), room_id="plain"),)
    )
    good = Timetable(
        assignments=(Assignment(event_id="e1", slot=_slot(9, 0, 10, 0), room_id="lab"),)
    )
    assert len(RoomSuitability().evaluate(bad, problem)) == 1
    assert RoomSuitability().evaluate(good, problem) == []


def test_soft_penalty_aggregates() -> None:
    problem = _two_session_problem()
    tt = Timetable(
        assignments=(
            Assignment(event_id="e1", slot=_slot(9, 0, 10, 0), room_id="r1"),
            Assignment(event_id="e2", slot=_slot(11, 0, 12, 0), room_id="r2"),
        )
    )
    # Só há uma janela de 1h (S2) -> penalização total 1.0.
    assert soft_penalty(tt, problem) == 1.0
