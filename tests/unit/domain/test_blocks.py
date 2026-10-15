"""Testes do modelo de blocos por tipologia (A2a): resolução de atributos por evento."""

from __future__ import annotations

from horarios.domain.model import (
    Course,
    Event,
    Instructor,
    Problem,
    Room,
    StudentGroup,
    TeachingBlock,
)


def test_problem_resolves_attributes_per_block() -> None:
    # Disciplina com T (prof A, 2h) e P (prof B, 2x1h, online, precisa de laboratório).
    problem = Problem(
        rooms=(Room(id="r", name="R", capacity=40),),
        instructors=(Instructor(id="pa", name="Ana"), Instructor(id="pb", name="Rui")),
        groups=(StudentGroup(id="g1", name="1A", size=30),),
        courses=(
            Course(
                id="c", name="C", programme="P", instructor_id="pa", group_ids=("g1",),
                blocks=(
                    TeachingBlock(kind="T", instructor_id="pa", session_minutes=(120,),
                                  group_ids=("g1",)),
                    TeachingBlock(kind="P", instructor_id="pb", session_minutes=(60, 60),
                                  group_ids=("g1",), online=True,
                                  required_features=frozenset({"laboratorio"})),
                ),
            ),
        ),
        events=(
            Event(id="c#T#0", course_id="c", block_index=0, session_index=0),
            Event(id="c#P#0", course_id="c", block_index=1, session_index=0),
            Event(id="c#P#1", course_id="c", block_index=1, session_index=1),
        ),
    )

    assert problem.event_duration("c#T#0") == 120
    assert problem.event_instructor_id("c#T#0") == "pa"
    assert problem.event_instructor_id("c#P#0") == "pb"  # docente diferente por bloco
    assert problem.event_online("c#P#1") is True
    assert problem.event_required_features("c#P#1") == frozenset({"laboratorio"})
    assert problem.event_duration("c#P#1") == 60
    assert problem.required_capacity("c#P#0") == 30


def test_problem_falls_back_to_course_for_legacy_events() -> None:
    problem = Problem(
        rooms=(Room(id="r", name="R", capacity=40),),
        instructors=(Instructor(id="i", name="Ana"),),
        groups=(StudentGroup(id="g", name="G", size=20),),
        courses=(
            Course(id="c", name="C", programme="P", instructor_id="i", group_ids=("g",),
                   weekly_minutes=90, online=True),
        ),
        events=(Event(id="c#1", course_id="c"),),  # sem block_index -> legado
    )

    assert problem.block_of_event("c#1") is None
    assert problem.event_duration("c#1") == 90
    assert problem.event_instructor_id("c#1") == "i"
    assert problem.event_group_ids("c#1") == ("g",)
    assert problem.event_online("c#1") is True
    assert problem.required_capacity("c#1") == 20
