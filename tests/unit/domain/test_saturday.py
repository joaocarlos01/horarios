"""Regra do sábado (H9): aulas ao sábado só se o curso o permitir (1b)."""

from __future__ import annotations

from datetime import time

from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
from horarios.domain.constraints.hard import SaturdayNotAllowed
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

SAT = TimeSlot(day=Day.SATURDAY, start=time(10, 0), end=time(11, 0))


def _problem(saturday: bool, unavail: frozenset[TimeSlot] = frozenset()) -> Problem:
    return Problem(
        rooms=(Room(id="r", name="R", capacity=40),),
        instructors=(Instructor(id="i", name="Ana", unavailability=unavail),),
        groups=(StudentGroup(id="g", name="G", size=20),),
        courses=(
            Course(
                id="c", name="C", programme="P", instructor_id="i", group_ids=("g",),
                weekly_minutes=60, saturday=saturday,
            ),
        ),
        events=(Event(id="c#1", course_id="c", session_index=0),),
    )


def test_h9_flags_saturday_when_course_forbids() -> None:
    tt = Timetable(assignments=(Assignment(event_id="c#1", slot=SAT, room_id="r"),))
    assert len(SaturdayNotAllowed().evaluate(tt, _problem(saturday=False))) == 1


def test_h9_allows_saturday_when_course_permits() -> None:
    tt = Timetable(assignments=(Assignment(event_id="c#1", slot=SAT, room_id="r"),))
    assert SaturdayNotAllowed().evaluate(tt, _problem(saturday=True)) == []


def test_greedy_respects_saturday_permission() -> None:
    # Docente indisponível de segunda a sexta -> só sobra o sábado.
    weekdays = frozenset(
        TimeSlot(day=d, start=time(8, 0), end=time(23, 0))
        for d in (Day.MONDAY, Day.TUESDAY, Day.WEDNESDAY, Day.THURSDAY, Day.FRIDAY)
    )
    # Sem permissão de sábado -> fica por colocar.
    forbidden = GreedyConstructiveGenerator().generate(_problem(False, weekdays))
    assert forbidden.unplaced == ("c#1",)
    # Com permissão -> colocado ao sábado.
    allowed = GreedyConstructiveGenerator().generate(_problem(True, weekdays))
    assert len(allowed.timetable) == 1
    assert allowed.timetable.assignments[0].slot.day == Day.SATURDAY
