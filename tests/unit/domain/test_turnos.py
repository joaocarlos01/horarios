"""Desdobramento em turnos (Fase 2): partição consistente, capacidade e conflitos.

Verifica o serviço puro (``split_block``, ``expand_common_audience``, ids) e o efeito no modelo:
capacidade por inscritos/turnos (``required_capacity``), e a solidez dos conflitos — uma aula
comum colide com qualquer turno (H2), turnos de letras diferentes são disjuntos (paralelizáveis),
e o mesmo docente em dois turnos é apanhado por H1.
"""

from __future__ import annotations

from datetime import time

from horarios.domain.constraints import NoGroupClash, NoInstructorClash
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
from horarios.domain.services.turnos import (
    expand_common_audience,
    split_block,
    turno_group_id,
    turno_group_ids,
)

MON_9 = TimeSlot(day=Day.MONDAY, start=time(9, 0), end=time(10, 30))
MON_10 = TimeSlot(day=Day.MONDAY, start=time(10, 0), end=time(11, 0))


def test_turno_ids() -> None:
    assert turno_group_id("INF2", 1) == "INF2§1"
    assert turno_group_ids("INF2", 3) == ("INF2§1", "INF2§2", "INF2§3")


def test_split_block_produces_one_block_per_turno() -> None:
    base = TeachingBlock(kind="P", instructor_id="i0", session_minutes=(90,), group_ids=("INF2",))
    blocks = split_block(base, "INF2", ["i1", None])
    assert len(blocks) == 2
    assert blocks[0].instructor_id == "i1"
    assert blocks[0].group_ids == ("INF2§1",)
    assert blocks[0].num_turnos == 2
    assert blocks[1].instructor_id is None  # a contratar
    assert blocks[1].group_ids == ("INF2§2",)
    assert blocks[1].session_minutes == (90,)


def test_split_block_noop_for_single_turno() -> None:
    base = TeachingBlock(kind="P", instructor_id="i0", session_minutes=(90,), group_ids=("INF2",))
    assert split_block(base, "INF2", ["i0"]) == (base,)


def test_expand_common_audience_retires_cohort() -> None:
    subs = {"INF2": ("INF2§1", "INF2§2")}
    assert expand_common_audience(("INF2",), subs) == ("INF2§1", "INF2§2")
    # Coorte sem turnos fica como está.
    assert expand_common_audience(("GE1",), subs) == ("GE1",)


def _split_problem(*, instructor_p1: str, instructor_p2: str) -> Problem:
    """Disciplina com um bloco comum (T) e um bloco desdobrado em 2 turnos (P)."""
    comum = TeachingBlock(
        kind="T", instructor_id="iT", session_minutes=(90,), group_ids=("INF2§1", "INF2§2")
    )
    p1 = TeachingBlock(
        kind="P",
        instructor_id=instructor_p1,
        session_minutes=(90,),
        group_ids=("INF2§1",),
        num_turnos=2,
    )
    p2 = TeachingBlock(
        kind="P",
        instructor_id=instructor_p2,
        session_minutes=(90,),
        group_ids=("INF2§2",),
        num_turnos=2,
    )
    course = Course(
        id="c1",
        name="C1",
        programme="INF",
        year=2,
        group_ids=("INF2§1", "INF2§2"),
        enrollment=120,
        blocks=(comum, p1, p2),
    )
    return Problem(
        rooms=(Room(id="r1", name="A", capacity=200), Room(id="r2", name="B", capacity=200)),
        instructors=(
            Instructor(id="iT", name="T"),
            Instructor(id="i1", name="Um"),
            Instructor(id="i2", name="Dois"),
        ),
        groups=(
            StudentGroup(id="INF2§1", name="INF2 T1", size=1),
            StudentGroup(id="INF2§2", name="INF2 T2", size=1),
        ),
        courses=(course,),
        events=(
            Event(id="eT", course_id="c1", block_index=0, session_index=0),
            Event(id="eP1", course_id="c1", block_index=1, session_index=0),
            Event(id="eP2", course_id="c1", block_index=2, session_index=0),
        ),
    )


def test_required_capacity_from_enrollment_and_turnos() -> None:
    problem = _split_problem(instructor_p1="i1", instructor_p2="i2")
    assert problem.required_capacity("eT") == 120  # aula comum -> inscritos inteiros
    assert problem.required_capacity("eP1") == 60  # turno -> 120 / 2
    assert problem.required_capacity("eP2") == 60


def test_common_class_clashes_with_any_turno() -> None:
    problem = _split_problem(instructor_p1="i1", instructor_p2="i2")
    # Aula comum sobreposta ao turno 1 -> partilham INF2§1 -> conflito H2.
    tt = Timetable(
        assignments=(
            Assignment(event_id="eT", slot=MON_9, room_id="r1"),
            Assignment(event_id="eP1", slot=MON_10, room_id="r2"),
        )
    )
    assert len(NoGroupClash().evaluate(tt, problem)) >= 1


def test_different_turnos_can_run_in_parallel() -> None:
    problem = _split_problem(instructor_p1="i1", instructor_p2="i2")
    # Turno 1 e turno 2 ao mesmo tempo, docentes diferentes -> sem H2 nem H1.
    tt = Timetable(
        assignments=(
            Assignment(event_id="eP1", slot=MON_9, room_id="r1"),
            Assignment(event_id="eP2", slot=MON_9, room_id="r2"),
        )
    )
    assert NoGroupClash().evaluate(tt, problem) == []
    assert NoInstructorClash().evaluate(tt, problem) == []


def test_same_instructor_turnos_clash_h1() -> None:
    problem = _split_problem(instructor_p1="i1", instructor_p2="i1")
    # Mesmo docente nos dois turnos, sobrepostos -> H1 força sequencial.
    tt = Timetable(
        assignments=(
            Assignment(event_id="eP1", slot=MON_9, room_id="r1"),
            Assignment(event_id="eP2", slot=MON_9, room_id="r2"),
        )
    )
    assert len(NoInstructorClash().evaluate(tt, problem)) == 1
