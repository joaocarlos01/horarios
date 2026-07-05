"""Testes do gerador construtivo greedy."""

from __future__ import annotations

from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
from horarios.domain.model import Course, Event, Instructor, Problem, Room, StudentGroup
from horarios.domain.services.evaluation import hard_violations


def test_greedy_produces_feasible_timetable() -> None:
    problem = Problem(
        rooms=(
            Room(id="r1", name="A", capacity=40),
            Room(id="r2", name="B", capacity=40),
        ),
        instructors=(Instructor(id="i1", name="Ana"), Instructor(id="i2", name="Rui")),
        groups=(
            StudentGroup(id="g1", name="T1", size=30),
            StudentGroup(id="g2", name="T2", size=30),
        ),
        courses=(
            Course(
                id="c1",
                name="C1",
                programme="P",
                instructor_id="i1",
                group_ids=("g1",),
                weekly_sessions=2,
                session_minutes=90,
            ),
            Course(
                id="c2",
                name="C2",
                programme="P",
                instructor_id="i2",
                group_ids=("g2",),
                weekly_sessions=2,
                session_minutes=90,
            ),
        ),
        events=(
            Event(id="c1#1", course_id="c1"),
            Event(id="c1#2", course_id="c1"),
            Event(id="c2#1", course_id="c2"),
            Event(id="c2#2", course_id="c2"),
        ),
    )

    result = GreedyConstructiveGenerator().generate(problem)

    assert result.unplaced == ()
    assert result.placed == 4
    assert hard_violations(result.timetable, problem) == []


def test_greedy_is_deterministic() -> None:
    problem = Problem(
        rooms=(Room(id="r1", name="A", capacity=40),),
        instructors=(Instructor(id="i1", name="Ana"),),
        groups=(StudentGroup(id="g1", name="T1", size=30),),
        courses=(
            Course(
                id="c1",
                name="C1",
                programme="P",
                instructor_id="i1",
                group_ids=("g1",),
                weekly_sessions=3,
                session_minutes=60,
            ),
        ),
        events=tuple(Event(id=f"c1#{n}", course_id="c1") for n in range(1, 4)),
    )

    a = GreedyConstructiveGenerator().generate(problem)
    b = GreedyConstructiveGenerator().generate(problem)
    assert a.timetable == b.timetable


def test_greedy_online_course_uses_virtual_room() -> None:
    # Sem qualquer sala física; a disciplina online tem de ir para a sala virtual.
    problem = Problem(
        rooms=(Room(id="teams", name="Teams", capacity=999, is_virtual=True),),
        instructors=(Instructor(id="i1", name="Ana"),),
        groups=(StudentGroup(id="g1", name="T1", size=40),),
        courses=(
            Course(
                id="c1",
                name="C1",
                programme="M",
                instructor_id="i1",
                group_ids=("g1",),
                online=True,
            ),
        ),
        events=(Event(id="c1#1", course_id="c1"),),
    )

    result = GreedyConstructiveGenerator().generate(problem)

    assert result.unplaced == ()
    assert result.timetable.assignments[0].room_id == "teams"
    assert hard_violations(result.timetable, problem) == []


def test_greedy_reports_unplaceable_event() -> None:
    # Sala demasiado pequena para a turma -> impossível colocar (H4).
    problem = Problem(
        rooms=(Room(id="small", name="P", capacity=10),),
        instructors=(Instructor(id="i1", name="Ana"),),
        groups=(StudentGroup(id="g1", name="T1", size=50),),
        courses=(Course(id="c1", name="C1", programme="P", instructor_id="i1", group_ids=("g1",)),),
        events=(Event(id="c1#1", course_id="c1"),),
    )

    result = GreedyConstructiveGenerator().generate(problem)

    assert result.unplaced == ("c1#1",)
    assert result.placed == 0
