"""Testes da harness de comparação de motores (com motores *fake*)."""

from __future__ import annotations

from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
from horarios.application.ports.outbound.timetable_generator import GenerationResult
from horarios.application.use_cases.engine_comparison import compare, evaluate_engine
from horarios.domain.model import Course, Event, Instructor, Problem, Room, StudentGroup, Timetable

_PROBLEM = Problem(
    rooms=(Room(id="r1", name="A", capacity=40),),
    instructors=(Instructor(id="i1", name="Ana"),),
    groups=(StudentGroup(id="g1", name="T1", size=30),),
    courses=(Course(id="c1", name="C1", programme="P", instructor_id="i1", group_ids=("g1",)),),
    events=(Event(id="c1#1", course_id="c1"), Event(id="c1#2", course_id="c1")),
)


class _FixedEngine:
    """Motor que devolve sempre o mesmo resultado."""

    def __init__(self, result: GenerationResult) -> None:
        self._result = result

    def generate(self, problem: Problem) -> GenerationResult:
        return self._result


def test_feasible_engine_reports_full_feasibility() -> None:
    feasible = GreedyConstructiveGenerator().generate(_PROBLEM)

    report = evaluate_engine("greedy", _FixedEngine(feasible), _PROBLEM, runs=3)

    assert report.feasibility_rate == 1.0
    assert report.mean_placed == 2.0
    assert report.best_soft is not None
    assert len(report.runs) == 3


def test_empty_engine_reports_no_feasibility() -> None:
    empty = GenerationResult(Timetable(), ("c1#1", "c1#2"))

    report = evaluate_engine("vazio", _FixedEngine(empty), _PROBLEM, runs=2)

    assert report.feasibility_rate == 0.0
    assert report.mean_placed == 0.0
    assert report.best_soft is None
    assert report.mean_soft is None


def test_compare_preserves_engine_order() -> None:
    feasible = GreedyConstructiveGenerator().generate(_PROBLEM)
    engines = {
        "a": _FixedEngine(feasible),
        "b": _FixedEngine(GenerationResult(Timetable(), ("c1#1", "c1#2"))),
    }

    reports = compare(_PROBLEM, engines, runs=1)

    assert [r.name for r in reports] == ["a", "b"]
    assert reports[0].feasibility_rate == 1.0
    assert reports[1].feasibility_rate == 0.0
