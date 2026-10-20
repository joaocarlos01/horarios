"""Testes da harness de comparação de motores (com motores *fake*)."""

from __future__ import annotations

from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
from horarios.application.ports.outbound.timetable_generator import GenerationResult
from horarios.application.use_cases.engine_comparison import (
    RunMetrics,
    compare,
    csv_header,
    csv_row,
    evaluate_engine,
    write_runs_csv,
)
from horarios.domain.model import Course, Event, Instructor, Problem, Room, StudentGroup, Timetable

_PROBLEM = Problem(
    rooms=(Room(id="r1", name="A", capacity=40),),
    instructors=(Instructor(id="i1", name="Ana"),),
    groups=(StudentGroup(id="g1", name="T1", size=30),),
    courses=(Course(id="c1", name="C1", programme="P", instructor_id="i1", group_ids=("g1",)),),
    events=(Event(id="c1#1", course_id="c1"), Event(id="c1#2", course_id="c1")),
)


class _FixedEngine:
    """Motor que devolve sempre o mesmo resultado (ignora a seed)."""

    def __init__(self, result: GenerationResult) -> None:
        self._result = result

    def generate(self, problem: Problem) -> GenerationResult:
        return self._result


def _fixed(result: GenerationResult) -> object:
    return lambda _seed: _FixedEngine(result)


def test_feasible_engine_reports_full_feasibility() -> None:
    feasible = GreedyConstructiveGenerator().generate(_PROBLEM)

    report = evaluate_engine("greedy", _fixed(feasible), _PROBLEM, seeds=(1, 2, 3))

    assert report.feasibility_rate == 1.0
    assert report.hard_valid_rate == 1.0
    assert report.mean_placed == 2.0
    assert report.mean_placement_rate == 1.0
    assert report.best_soft is not None
    assert len(report.runs) == 3
    assert [r.seed for r in report.runs] == [1, 2, 3]


def test_empty_engine_is_hard_valid_but_not_feasible() -> None:
    # Horário vazio: sem violações hard (válido) mas com eventos por colocar (não completo).
    empty = GenerationResult(Timetable(), ("c1#1", "c1#2"))

    report = evaluate_engine("vazio", _fixed(empty), _PROBLEM, seeds=(1, 2))

    assert report.feasibility_rate == 0.0  # nada completo
    assert report.hard_valid_rate == 1.0  # mas sem violações hard
    assert report.mean_placed == 0.0
    run = report.runs[0]
    assert run.placement_rate == 0.0
    assert run.soft_per_placed is None  # nada colocado -> indefinido, não zero
    assert run.unplaced_ids == ("c1#1", "c1#2")


def test_compare_preserves_engine_order() -> None:
    feasible = GreedyConstructiveGenerator().generate(_PROBLEM)
    engines = {
        "a": _fixed(feasible),
        "b": _fixed(GenerationResult(Timetable(), ("c1#1", "c1#2"))),
    }

    reports = compare(_PROBLEM, engines, seeds=(7,))

    assert [r.name for r in reports] == ["a", "b"]
    assert reports[0].feasibility_rate == 1.0
    assert reports[1].feasibility_rate == 0.0


def test_csv_row_has_one_column_per_constraint() -> None:
    feasible = GreedyConstructiveGenerator().generate(_PROBLEM)
    report = evaluate_engine("greedy", _fixed(feasible), _PROBLEM, seeds=(42,), config="iters=0")

    header = csv_header()
    row = csv_row(report.runs[0])

    assert len(header) == len(row)
    for cid in ("H1", "H9", "S1", "S5"):
        assert cid in header


def test_write_runs_csv_writes_one_row_per_run(tmp_path) -> None:  # type: ignore[no-untyped-def]
    feasible = GreedyConstructiveGenerator().generate(_PROBLEM)
    report = evaluate_engine("greedy", _fixed(feasible), _PROBLEM, seeds=(1, 2, 3))

    out = tmp_path / "runs.csv"
    written = write_runs_csv(out, [report])

    assert written == 3
    lines = out.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 4  # cabeçalho + 3 execuções


def test_run_metrics_feasible_requires_all_placed() -> None:
    partial = RunMetrics(
        engine="x",
        seed=1,
        config="",
        seconds=0.0,
        placed=1,
        total=2,
        hard_total=0,
        soft_total=0.0,
        h_by_type={},
        soft_by_component={},
        unplaced_ids=("c1#2",),
    )
    assert partial.hard_valid is True
    assert partial.feasible is False
    assert partial.placement_rate == 0.5
