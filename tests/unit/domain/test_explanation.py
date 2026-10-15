"""Testes da camada de explicabilidade (diagnóstico e explicação de não-colocados)."""

from __future__ import annotations

from datetime import time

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
from horarios.domain.services.explanation import (
    diagnose,
    explain_assignment,
    explain_free_request,
    explain_unplaced,
    soft_breakdown,
)


def test_soft_breakdown_has_all_constraints() -> None:
    problem = Problem(
        rooms=(Room(id="r1", name="A", capacity=30),),
        instructors=(Instructor(id="i1", name="Ana"),),
        groups=(StudentGroup(id="g1", name="T1", size=20),),
        courses=(Course(id="c1", name="C1", programme="P", instructor_id="i1", group_ids=("g1",)),),
        events=(Event(id="c1#1", course_id="c1"),),
    )
    tt = Timetable(
        assignments=(
            Assignment(
                event_id="c1#1",
                slot=TimeSlot(day=Day.MONDAY, start=time(9, 0), end=time(10, 0)),
                room_id="r1",
            ),
        )
    )
    breakdown = soft_breakdown(tt, problem)
    assert [b.constraint_id for b in breakdown] == ["S1", "S2", "S3", "S4", "S5"]


def test_explain_unplaced_identifies_no_room() -> None:
    problem = Problem(
        rooms=(Room(id="small", name="P", capacity=10),),
        instructors=(Instructor(id="i1", name="Ana"),),
        groups=(StudentGroup(id="g1", name="T1", size=50),),
        courses=(
            Course(id="c1", name="Cheia", programme="P", instructor_id="i1", group_ids=("g1",)),
        ),
        events=(Event(id="c1#1", course_id="c1"),),
    )
    reason = explain_unplaced(problem, Timetable(), "c1#1")
    assert reason.reason == "sem_sala"
    assert "capacidade" in reason.suggestion


def test_explain_unplaced_placeable_when_free() -> None:
    problem = Problem(
        rooms=(Room(id="r1", name="A", capacity=40),),
        instructors=(Instructor(id="i1", name="Ana"),),
        groups=(StudentGroup(id="g1", name="T1", size=30),),
        courses=(Course(id="c1", name="C1", programme="P", instructor_id="i1", group_ids=("g1",)),),
        events=(Event(id="c1#1", course_id="c1"),),
    )
    reason = explain_unplaced(problem, Timetable(), "c1#1")
    assert reason.reason == "colocavel"


def test_explain_assignment_justifies_placed_event() -> None:
    problem = Problem(
        rooms=(Room(id="r1", name="Sala A", capacity=40),),
        instructors=(Instructor(id="i1", name="Ana"),),
        groups=(StudentGroup(id="g1", name="T1", size=30),),
        courses=(Course(id="c1", name="C1", programme="P", instructor_id="i1", group_ids=("g1",)),),
        events=(Event(id="c1#1", course_id="c1"),),
    )
    tt = Timetable(
        assignments=(
            Assignment(
                event_id="c1#1",
                slot=TimeSlot(day=Day.MONDAY, start=time(9, 0), end=time(10, 0)),
                room_id="r1",
            ),
        )
    )
    exp = explain_assignment(problem, tt, "c1#1")
    assert exp.placed is True
    assert any("H4" in s for s in exp.satisfies)
    assert exp.trade_offs  # sem penalizações -> nota positiva


def test_explain_assignment_reports_unplaced() -> None:
    problem = Problem(
        rooms=(Room(id="small", name="P", capacity=10),),
        instructors=(Instructor(id="i1", name="Ana"),),
        groups=(StudentGroup(id="g1", name="T1", size=50),),
        courses=(Course(id="c1", name="C1", programme="P", instructor_id="i1", group_ids=("g1",)),),
        events=(Event(id="c1#1", course_id="c1"),),
    )
    exp = explain_assignment(problem, Timetable(), "c1#1")
    assert exp.placed is False


def _friday_problem() -> tuple[Problem, TimeSlot]:
    fri = TimeSlot(day=Day.FRIDAY, start=time(14, 0), end=time(15, 0))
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
                weekly_minutes=60,
            ),
        ),
        events=(Event(id="c1#1", course_id="c1"),),
    )
    return problem, fri


def test_free_request_movable_blocker_is_feasible() -> None:
    problem, fri = _friday_problem()
    tt = Timetable(assignments=(Assignment(event_id="c1#1", slot=fri, room_id="r1"),))
    result = explain_free_request(problem, tt, fri, group_id="g1")
    assert len(result.blockers) == 1
    assert result.feasible is True  # há muitos outros slots livres


def test_free_request_bottleneck_when_no_alternative() -> None:
    problem, fri = _friday_problem()
    tt = Timetable(assignments=(Assignment(event_id="c1#1", slot=fri, room_id="r1"),))
    # Grelha reduzida à própria janela: a aula não tem para onde ir.
    result = explain_free_request(
        problem,
        tt,
        fri,
        group_id="g1",
        days=(Day.FRIDAY,),
        first_start=time(14, 0),
        last_start=time(14, 0),
    )
    assert result.feasible is False
    assert result.blockers[0].movable is False


def test_diagnose_counts_placed_and_unplaced() -> None:
    problem = Problem(
        rooms=(Room(id="small", name="P", capacity=10),),
        instructors=(Instructor(id="i1", name="Ana"),),
        groups=(StudentGroup(id="g1", name="T1", size=50),),
        courses=(Course(id="c1", name="C1", programme="P", instructor_id="i1", group_ids=("g1",)),),
        events=(Event(id="c1#1", course_id="c1"),),
    )
    report = diagnose(problem, Timetable())
    assert report.total_events == 1
    assert report.placed == 0
    assert report.hard_violations == 0
    assert len(report.unplaced_reasons) == 1
    assert report.unplaced_reasons[0].reason == "sem_sala"
