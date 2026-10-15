"""Testes do online por dia do programa (A5): motor usa sala virtual + restrição H7."""

from __future__ import annotations

from datetime import time

from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
from horarios.domain.model import (
    Assignment,
    Course,
    Day,
    Event,
    Instructor,
    Problem,
    ProgrammeOnlineDay,
    Room,
    StudentGroup,
    TimeSlot,
    Timetable,
)
from horarios.domain.services.evaluation import hard_violations


def _problem() -> Problem:
    return Problem(
        rooms=(
            Room(id="r", name="R", capacity=40),
            Room(id="teams", name="Teams", capacity=999, is_virtual=True),
        ),
        instructors=(Instructor(id="i", name="Ana"),),
        groups=(StudentGroup(id="g", name="G", size=30),),
        courses=(
            Course(id="c", name="Sim", programme="MIA", instructor_id="i",
                   group_ids=("g",), weekly_minutes=60),
        ),
        events=(Event(id="c#1", course_id="c"),),
        online_days=(ProgrammeOnlineDay(programme="MIA", day=Day.MONDAY),),
    )


def test_greedy_uses_virtual_room_on_programme_online_day() -> None:
    problem = _problem()
    result = GreedyConstructiveGenerator().generate(problem)

    a = result.timetable.of_event("c#1")
    assert a is not None
    assert a.slot.day == Day.MONDAY  # a grelha começa à segunda
    assert problem.room(a.room_id).is_virtual  # segunda é dia online de MIA -> sala virtual
    assert hard_violations(result.timetable, problem) == []


def test_h7_flags_physical_room_on_online_day() -> None:
    problem = _problem()
    physical_monday = Timetable(
        assignments=(
            Assignment(
                event_id="c#1",
                slot=TimeSlot(day=Day.MONDAY, start=time(9, 0), end=time(10, 0)),
                room_id="r",
            ),
        )
    )

    assert len(hard_violations(physical_monday, problem)) >= 1  # H7 dispara


def test_h7_ignores_other_days() -> None:
    problem = _problem()
    physical_tuesday = Timetable(
        assignments=(
            Assignment(
                event_id="c#1",
                slot=TimeSlot(day=Day.TUESDAY, start=time(9, 0), end=time(10, 0)),
                room_id="r",
            ),
        )
    )

    assert hard_violations(physical_tuesday, problem) == []  # terça não é dia online de MIA
