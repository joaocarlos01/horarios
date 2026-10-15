"""Testes do regime diurno/pós-laboral: restrição H6 + o motor a respeitá-la."""

from __future__ import annotations

from datetime import time

from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
from horarios.domain.constraints.hard import WithinShiftWindow
from horarios.domain.model import (
    Assignment,
    Course,
    Day,
    Event,
    Instructor,
    Problem,
    Room,
    ShiftWindow,
    StudentGroup,
    TimeSlot,
    Timetable,
)
from horarios.domain.services.evaluation import hard_violations

_WINDOWS = (
    ShiftWindow(shift="diurno", start=time(8, 0), end=time(19, 0)),
    ShiftWindow(shift="pos_laboral", start=time(18, 0), end=time(23, 0)),
)


def _problem(shift: str | None) -> Problem:
    return Problem(
        rooms=(Room(id="r", name="R", capacity=40),),
        instructors=(Instructor(id="i", name="Ana"),),
        groups=(StudentGroup(id="g", name="G", size=20),),
        courses=(
            Course(
                id="c", name="Disc", programme="P", instructor_id="i",
                group_ids=("g",), weekly_minutes=60, shift=shift,
            ),
        ),
        events=(Event(id="c#1", course_id="c"),),
        shift_windows=_WINDOWS,
    )


def _at(start: time) -> Timetable:
    slot = TimeSlot(day=Day.MONDAY, start=start, end=time(start.hour + 1, start.minute))
    return Timetable(assignments=(Assignment(event_id="c#1", slot=slot, room_id="r"),))


def test_h6_flags_pos_laboral_in_the_morning() -> None:
    problem = _problem("pos_laboral")
    assert len(WithinShiftWindow().evaluate(_at(time(9, 0)), problem)) == 1
    assert WithinShiftWindow().evaluate(_at(time(19, 0)), problem) == []


def test_h6_ignores_courses_without_shift() -> None:
    problem = _problem(None)
    assert WithinShiftWindow().evaluate(_at(time(9, 0)), problem) == []


def test_greedy_places_pos_laboral_in_the_evening() -> None:
    result = GreedyConstructiveGenerator().generate(_problem("pos_laboral"))

    assert result.placed == 1
    placement = result.timetable.assignments[0]
    assert placement.slot.start >= time(18, 0)
    assert placement.slot.end <= time(23, 0)
    assert hard_violations(result.timetable, _problem("pos_laboral")) == []


def test_greedy_places_diurno_in_the_daytime() -> None:
    result = GreedyConstructiveGenerator().generate(_problem("diurno"))

    assert result.placed == 1
    assert result.timetable.assignments[0].slot.end <= time(19, 0)
    assert hard_violations(result.timetable, _problem("diurno")) == []
