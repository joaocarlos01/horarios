"""Alterações de cenário (B3a): overrides de disponibilidade aplicados ao ``Problem``."""

from __future__ import annotations

from datetime import time

import pytest

from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
from horarios.domain.constraints.hard import InstructorUnavailable, RoomUnavailable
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
from horarios.domain.services.scenario import (
    INSTRUCTOR_UNAVAILABLE,
    ROOM_UNAVAILABLE,
    ScenarioChange,
    apply_scenario_changes,
)

MON_9 = TimeSlot(day=Day.MONDAY, start=time(9, 0), end=time(10, 0))


def _problem() -> Problem:
    return Problem(
        rooms=(Room(id="r1", name="Sala 1", capacity=30),),
        instructors=(Instructor(id="i1", name="Ana"),),
        groups=(StudentGroup(id="g1", name="T1", size=20),),
        courses=(Course(id="c1", name="C1", programme="P", instructor_id="i1", group_ids=("g1",)),),
        events=(Event(id="e1", course_id="c1"),),
    )


def test_apply_room_unavailable_is_indexed_and_flagged() -> None:
    changes = [ScenarioChange(ROOM_UNAVAILABLE, "r1", Day.MONDAY, time(9, 0), time(10, 0))]
    modified = apply_scenario_changes(_problem(), changes)

    # Reconstruído com índices frescos: room("r1") já traz a indisponibilidade.
    assert MON_9 in modified.room("r1").unavailability

    tt = Timetable(assignments=(Assignment(event_id="e1", slot=MON_9, room_id="r1"),))
    assert len(RoomUnavailable().evaluate(tt, modified)) == 1


def test_apply_instructor_unavailable_is_flagged() -> None:
    changes = [ScenarioChange(INSTRUCTOR_UNAVAILABLE, "i1", Day.MONDAY, time(9, 0), time(10, 0))]
    modified = apply_scenario_changes(_problem(), changes)

    assert MON_9 in modified.instructor("i1").unavailability
    tt = Timetable(assignments=(Assignment(event_id="e1", slot=MON_9, room_id="r1"),))
    assert len(InstructorUnavailable().evaluate(tt, modified)) == 1


def test_base_problem_is_unchanged() -> None:
    base = _problem()
    apply_scenario_changes(base, [ScenarioChange(ROOM_UNAVAILABLE, "r1", Day.MONDAY, time(9, 0), time(10, 0))])
    assert base.room("r1").unavailability == frozenset()  # imutável


def test_greedy_avoids_unavailable_room() -> None:
    # Sala 1 indisponível toda a segunda-feira -> o evento tem de ir para outro dia.
    changes = [ScenarioChange(ROOM_UNAVAILABLE, "r1", Day.MONDAY, time(8, 0), time(23, 0))]
    modified = apply_scenario_changes(_problem(), changes)

    result = GreedyConstructiveGenerator().generate(modified)
    assert len(result.timetable) == 1
    assert result.timetable.assignments[0].slot.day != Day.MONDAY


def test_unknown_change_kind_raises() -> None:
    with pytest.raises(ValueError, match="desconhecido"):
        apply_scenario_changes(
            _problem(), [ScenarioChange("nope", "r1", Day.MONDAY, time(9, 0), time(10, 0))]
        )
