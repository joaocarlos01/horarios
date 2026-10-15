"""S5 — hora de almoço: turmas diurnas precisam de 1h contígua livre em 12:00–13:30."""

from __future__ import annotations

from datetime import time

from horarios.domain.constraints import LunchBreak
from horarios.domain.model import (
    Assignment,
    Course,
    Day,
    Event,
    Problem,
    Room,
    StudentGroup,
    TimeSlot,
    Timetable,
)


def _slot(h1: int, m1: int, h2: int, m2: int) -> TimeSlot:
    return TimeSlot(day=Day.MONDAY, start=time(h1, m1), end=time(h2, m2))


def _problem(shift: str | None) -> Problem:
    return Problem(
        rooms=(Room(id="r1", name="A", capacity=30),),
        groups=(StudentGroup(id="g1", name="T1", size=20),),
        courses=(
            Course(id="c1", name="C1", programme="P", group_ids=("g1",), shift=shift),
        ),
        events=(Event(id="e1", course_id="c1"), Event(id="e2", course_id="c1")),
    )


def test_ok_when_hour_free_at_edge() -> None:
    # Aula 12:00–12:30 deixa 12:30–13:30 (60 min) livres -> sem violação.
    problem = _problem("diurno")
    tt = Timetable(assignments=(Assignment(event_id="e1", slot=_slot(12, 0, 12, 30), room_id="r1"),))
    assert LunchBreak().evaluate(tt, problem) == []


def test_ok_when_no_class_near_lunch() -> None:
    problem = _problem("diurno")
    tt = Timetable(assignments=(Assignment(event_id="e1", slot=_slot(9, 0, 10, 30), room_id="r1"),))
    assert LunchBreak().evaluate(tt, problem) == []


def test_violation_when_lunch_window_too_full() -> None:
    # Aula 12:00–13:00 deixa só 13:00–13:30 (30 min) livres -> violação.
    problem = _problem("diurno")
    tt = Timetable(assignments=(Assignment(event_id="e1", slot=_slot(12, 0, 13, 0), room_id="r1"),))
    violations = LunchBreak().evaluate(tt, problem)
    assert len(violations) == 1
    assert violations[0].penalty == 0.5  # (60-30)/60


def test_no_lunch_for_pos_laboral() -> None:
    problem = _problem("pos_laboral")
    tt = Timetable(assignments=(Assignment(event_id="e1", slot=_slot(12, 0, 13, 0), room_id="r1"),))
    assert LunchBreak().evaluate(tt, problem) == []
