"""Função-objetivo CB-CTT: verifica as quatro componentes num caso controlado."""

from __future__ import annotations

from datetime import time

from horarios.domain.constraints.cbctt import cbctt_cost, cbctt_hard_violations
from horarios.domain.model import (
    Assignment,
    Course,
    Day,
    Event,
    Instructor,
    Problem,
    Room,
    StudentGroup,
    TeachingBlock,
    TimeSlot,
    Timetable,
)


def _problem() -> Problem:
    block = TeachingBlock(kind="L", instructor_id="t", session_minutes=(60, 60), group_ids=("q",))
    return Problem(
        rooms=(Room(id="r", name="r", capacity=10),),
        instructors=(Instructor(id="t", name="t"),),
        groups=(StudentGroup(id="q", name="q", size=1),),
        courses=(
            Course(
                id="c", name="c", programme="CBCTT", instructor_id="t",
                group_ids=("q",), enrollment=20, saturday=True, blocks=(block,),
            ),
        ),
        events=(
            Event(id="c#0", course_id="c", block_index=0, session_index=0),
            Event(id="c#1", course_id="c", block_index=0, session_index=1),
        ),
    )


def test_cbctt_cost_components() -> None:
    problem = _problem()
    # Ambas as aulas na segunda, períodos 0 (08:00) e 2 (10:00), mesma sala.
    tt = Timetable(
        assignments=(
            Assignment(event_id="c#0", slot=TimeSlot(day=Day.MONDAY, start=time(8, 0), end=time(9, 0)), room_id="r"),
            Assignment(event_id="c#1", slot=TimeSlot(day=Day.MONDAY, start=time(10, 0), end=time(11, 0)), room_id="r"),
        )
    )
    cost = cbctt_cost(tt, problem, min_days={"c": 2})
    assert cost.room_capacity == 20  # 2 aulas * (20 - 10)
    assert cost.min_working_days == 1  # usa 1 dia, precisa de 2
    assert cost.isolated_lectures == 2  # períodos {0,2}: ambos isolados
    assert cost.room_stability == 0  # 1 só sala
    assert cost.total == 20 * 1 + 1 * 5 + 2 * 2 + 0 * 1  # = 29
    assert cbctt_hard_violations(tt, problem) == 0


def test_cbctt_adjacent_not_isolated() -> None:
    problem = _problem()
    # Períodos 0 e 1 (adjacentes) -> nenhuma isolada.
    tt = Timetable(
        assignments=(
            Assignment(event_id="c#0", slot=TimeSlot(day=Day.MONDAY, start=time(8, 0), end=time(9, 0)), room_id="r"),
            Assignment(event_id="c#1", slot=TimeSlot(day=Day.MONDAY, start=time(9, 0), end=time(10, 0)), room_id="r"),
        )
    )
    assert cbctt_cost(tt, problem, min_days={"c": 2}).isolated_lectures == 0
