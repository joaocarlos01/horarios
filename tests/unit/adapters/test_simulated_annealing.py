"""Testes da fase de melhoria por Simulated Annealing."""

from __future__ import annotations

from datetime import time

from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
from horarios.adapters.outbound.optimizers.simulated_annealing import SimulatedAnnealingOptimizer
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
from horarios.domain.services.evaluation import hard_violations, soft_penalty


def _problem() -> Problem:
    return Problem(
        rooms=(Room(id="r1", name="A", capacity=40), Room(id="r2", name="B", capacity=40)),
        instructors=(Instructor(id="i1", name="Ana"), Instructor(id="i2", name="Rui")),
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
            Course(
                id="c2",
                name="C2",
                programme="P",
                instructor_id="i2",
                group_ids=("g1",),
                weekly_minutes=60,
            ),
        ),
        events=(Event(id="c1#1", course_id="c1"), Event(id="c2#1", course_id="c2")),
    )


def test_sa_keeps_timetable_feasible() -> None:
    problem = _problem()
    initial = GreedyConstructiveGenerator().generate(problem)
    result = SimulatedAnnealingOptimizer(max_iterations=500).optimize(problem, initial.timetable)
    assert hard_violations(result.timetable, problem) == []


def test_sa_trace_records_progress() -> None:
    problem = _problem()
    initial = GreedyConstructiveGenerator().generate(problem)
    trace: list[tuple[int, float, float, float, int, int]] = []
    SimulatedAnnealingOptimizer(max_iterations=500, seed=1).optimize(
        problem, initial.timetable, trace=trace, trace_every=100
    )
    assert len(trace) >= 2  # ponto inicial + final (+ intermédios)
    assert trace[0][0] == 0 and trace[-1][0] == 500  # começa em 0, acaba no nº de iterações
    assert [row[0] for row in trace] == sorted(row[0] for row in trace)  # iterações não-decrescentes


def test_sa_trace_is_opt_in() -> None:
    # Sem trace, o comportamento é idêntico (trace não altera o resultado).
    problem = _problem()
    initial = GreedyConstructiveGenerator().generate(problem)
    base = SimulatedAnnealingOptimizer(max_iterations=300, seed=3).optimize(problem, initial.timetable)
    traced = SimulatedAnnealingOptimizer(max_iterations=300, seed=3).optimize(
        problem, initial.timetable, trace=[]
    )
    assert base.timetable == traced.timetable


def test_sa_is_deterministic() -> None:
    problem = _problem()
    initial = GreedyConstructiveGenerator().generate(problem)
    a = SimulatedAnnealingOptimizer(max_iterations=300, seed=1).optimize(problem, initial.timetable)
    b = SimulatedAnnealingOptimizer(max_iterations=300, seed=1).optimize(problem, initial.timetable)
    assert a.timetable == b.timetable


def test_sa_reduces_idle_gap_penalty() -> None:
    # Estado inicial com janela de 2h entre as duas aulas da mesma turma.
    problem = _problem()
    g1 = TimeSlot(day=Day.MONDAY, start=time(9, 0), end=time(10, 0))
    g2 = TimeSlot(day=Day.MONDAY, start=time(12, 0), end=time(13, 0))
    start = Timetable(
        assignments=(
            Assignment(event_id="c1#1", slot=g1, room_id="r1"),
            Assignment(event_id="c2#1", slot=g2, room_id="r2"),
        )
    )
    before = soft_penalty(start, problem)
    result = SimulatedAnnealingOptimizer(max_iterations=2000, seed=7).optimize(problem, start)
    assert result.soft_penalty <= before
    assert hard_violations(result.timetable, problem) == []


def test_sa_places_unplaced_event_when_features_are_soft() -> None:
    # Disciplina exige 'computadores' mas só há sala sem features: greedy não coloca (feature
    # tratada como hard na construção), mas o SA coloca (feature é soft, S4 penaliza).
    problem = Problem(
        rooms=(Room(id="plain", name="Sala", capacity=40),),
        instructors=(Instructor(id="i1", name="Ana"),),
        groups=(StudentGroup(id="g1", name="T1", size=30),),
        courses=(
            Course(
                id="c1",
                name="C1",
                programme="P",
                instructor_id="i1",
                group_ids=("g1",),
                required_features=frozenset({"computadores"}),
            ),
        ),
        events=(Event(id="c1#1", course_id="c1"),),
    )
    initial = GreedyConstructiveGenerator().generate(problem)
    assert initial.unplaced == ("c1#1",)  # greedy não coloca (sem sala com features)

    result = SimulatedAnnealingOptimizer(max_iterations=500).optimize(problem, initial.timetable)
    assert result.unplaced == ()  # SA coloca, pagando penalização S4
    assert hard_violations(result.timetable, problem) == []
