"""Docente opcional / inativo (Fase 1): eventos sem docente efetivo não impõem H1/H5.

Cobre a regra central: ``Problem.event_instructor_id`` devolve ``None`` quando a disciplina
não tem docente ("a contratar") ou quando o docente está inativo — e, nesse caso, as restrições
de docente (H1 choque, H5 indisponibilidade) deixam de se aplicar e a aula continua colocável.
"""

from __future__ import annotations

from datetime import time

from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
from horarios.domain.constraints import InstructorUnavailable, NoInstructorClash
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
from horarios.domain.services.evaluation import hard_violations

MON_9 = TimeSlot(day=Day.MONDAY, start=time(9, 0), end=time(10, 30))
MON_10 = TimeSlot(day=Day.MONDAY, start=time(10, 0), end=time(11, 0))


def _problem(*, instructors: tuple[Instructor, ...], courses: tuple[Course, ...]) -> Problem:
    return Problem(
        rooms=(Room(id="r1", name="A", capacity=40), Room(id="r2", name="B", capacity=40)),
        instructors=instructors,
        groups=(
            StudentGroup(id="g1", name="T1", size=20),
            StudentGroup(id="g2", name="T2", size=20),
        ),
        courses=courses,
        events=(Event(id="e1", course_id="c1"), Event(id="e2", course_id="c2")),
    )


def test_event_instructor_id_none_when_unassigned() -> None:
    problem = _problem(
        instructors=(Instructor(id="i1", name="Ana"),),
        courses=(
            Course(id="c1", name="C1", programme="P", instructor_id=None, group_ids=("g1",)),
            Course(id="c2", name="C2", programme="P", instructor_id="i1", group_ids=("g2",)),
        ),
    )
    assert problem.event_instructor_id("e1") is None
    assert problem.event_instructor_id("e2") == "i1"


def test_event_instructor_id_none_when_inactive() -> None:
    problem = _problem(
        instructors=(Instructor(id="i1", name="Ana", active=False),),
        courses=(
            Course(id="c1", name="C1", programme="P", instructor_id="i1", group_ids=("g1",)),
            Course(id="c2", name="C2", programme="P", instructor_id="i1", group_ids=("g2",)),
        ),
    )
    # Docente inativo -> tratado como "a contratar".
    assert problem.event_instructor_id("e1") is None


def test_no_h1_between_events_without_instructor() -> None:
    # Dois eventos "a contratar" sobrepostos não constituem choque de docente (H1).
    problem = _problem(
        instructors=(Instructor(id="i1", name="Ana", active=False),),
        courses=(
            Course(id="c1", name="C1", programme="P", instructor_id=None, group_ids=("g1",)),
            Course(id="c2", name="C2", programme="P", instructor_id="i1", group_ids=("g2",)),
        ),
    )
    tt = Timetable(
        assignments=(
            Assignment(event_id="e1", slot=MON_9, room_id="r1"),  # sem docente
            Assignment(event_id="e2", slot=MON_10, room_id="r2"),  # docente inativo -> None
        )
    )
    assert NoInstructorClash().evaluate(tt, problem) == []


def test_no_h5_when_instructor_inactive() -> None:
    # Indisponibilidade de um docente inativo não deve bloquear a colocação (H5 não se aplica).
    problem = _problem(
        instructors=(
            Instructor(id="i1", name="Ana", active=False, unavailability=frozenset({MON_9})),
        ),
        courses=(
            Course(id="c1", name="C1", programme="P", instructor_id="i1", group_ids=("g1",)),
            Course(id="c2", name="C2", programme="P", instructor_id=None, group_ids=("g2",)),
        ),
    )
    tt = Timetable(assignments=(Assignment(event_id="e1", slot=MON_9, room_id="r1"),))
    assert InstructorUnavailable().evaluate(tt, problem) == []


def test_greedy_places_course_without_instructor() -> None:
    problem = Problem(
        rooms=(Room(id="r1", name="A", capacity=40),),
        instructors=(),
        groups=(StudentGroup(id="g1", name="T1", size=20),),
        courses=(
            Course(
                id="c1",
                name="C1",
                programme="P",
                instructor_id=None,
                group_ids=("g1",),
                weekly_minutes=60,
            ),
        ),
        events=(Event(id="c1#1", course_id="c1"),),
    )
    result = GreedyConstructiveGenerator().generate(problem)
    assert result.unplaced == ()
    assert hard_violations(result.timetable, problem) == []
