"""Comparação de motores de geração de horários (Greedy vs Greedy+SA) sobre a mesma instância.

Base do capítulo de resultados. Para cada motor corre-se uma execução por *seed* (um motor por
seed — ver :mod:`horarios.adapters.outbound.optimizers.generator_factory`) e recolhem-se métricas
comparáveis e **desagregadas** por execução:

* viabilidade distinguindo *completa* (:pyattr:`RunMetrics.feasible` — sem violações hard e com
  todos os eventos colocados) de *válida* (:pyattr:`RunMetrics.hard_valid` — sem violações hard,
  admitindo eventos por colocar);
* taxa de colocação e penalização soft **por evento colocado** (comparável entre horários com
  colocações diferentes — um horário vazio teria zero intervalos);
* violações hard por restrição (H1–H9) e penalização soft por componente (S1–S5);
* seed, configuração e lista de eventos não colocados.

Cada execução é exportável como uma linha de CSV (:func:`write_runs_csv`), com colunas estáveis
para cada restrição, de modo a reconstruir todas as tabelas a partir do mesmo conjunto de corridas.
"""

from __future__ import annotations

import csv
import time as _time
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from horarios.application.ports.outbound.timetable_generator import TimetableGenerator
from horarios.domain.constraints import ALL_HARD, ALL_SOFT
from horarios.domain.model import Problem
from horarios.domain.services.evaluation import hard_violations, soft_violations

EngineFactory = Callable[[int], TimetableGenerator]
"""Constrói um motor para uma dada *seed* (um motor por seed — ver C2)."""

_HARD_IDS: tuple[str, ...] = tuple(c.id for c in ALL_HARD)
_SOFT_IDS: tuple[str, ...] = tuple(c.id for c in ALL_SOFT)


@dataclass(frozen=True)
class RunMetrics:
    """Métricas de uma execução de um motor, com desagregação por restrição."""

    engine: str
    seed: int
    config: str
    seconds: float
    placed: int
    total: int
    hard_total: int
    soft_total: float
    h_by_type: Mapping[str, int]
    soft_by_component: Mapping[str, float]
    unplaced_ids: tuple[str, ...]

    @property
    def hard_valid(self) -> bool:
        """Sem violações hard (eventos por colocar são admitidos)."""
        return self.hard_total == 0

    @property
    def feasible(self) -> bool:
        """Completo e válido: sem violações hard **e** com todos os eventos colocados."""
        return self.hard_total == 0 and self.placed == self.total

    @property
    def placement_rate(self) -> float:
        return self.placed / self.total if self.total else 0.0

    @property
    def soft_per_placed(self) -> float | None:
        """Penalização soft por evento colocado (``None`` se nada foi colocado)."""
        return self.soft_total / self.placed if self.placed else None


@dataclass(frozen=True)
class EngineReport:
    """Agregado das execuções de um motor. As estatísticas soft usam as execuções *válidas*."""

    name: str
    runs: tuple[RunMetrics, ...]

    @property
    def feasibility_rate(self) -> float:
        return sum(r.feasible for r in self.runs) / len(self.runs) if self.runs else 0.0

    @property
    def hard_valid_rate(self) -> float:
        return sum(r.hard_valid for r in self.runs) / len(self.runs) if self.runs else 0.0

    @property
    def mean_seconds(self) -> float:
        return sum(r.seconds for r in self.runs) / len(self.runs) if self.runs else 0.0

    @property
    def mean_placed(self) -> float:
        return sum(r.placed for r in self.runs) / len(self.runs) if self.runs else 0.0

    @property
    def mean_placement_rate(self) -> float:
        return sum(r.placement_rate for r in self.runs) / len(self.runs) if self.runs else 0.0

    @property
    def best_soft(self) -> float | None:
        """Menor penalização soft entre as execuções *válidas* (``None`` se nenhuma o for)."""
        valid = [r.soft_total for r in self.runs if r.hard_valid]
        return min(valid) if valid else None

    @property
    def mean_soft(self) -> float | None:
        valid = [r.soft_total for r in self.runs if r.hard_valid]
        return sum(valid) / len(valid) if valid else None

    @property
    def mean_soft_per_placed(self) -> float | None:
        values = [r.soft_per_placed for r in self.runs if r.hard_valid and r.soft_per_placed is not None]
        return sum(values) / len(values) if values else None


def measure_run(
    name: str,
    engine: TimetableGenerator,
    problem: Problem,
    *,
    seed: int,
    config: str = "",
) -> RunMetrics:
    """Corre ``engine`` uma vez sobre ``problem`` e devolve as métricas desagregadas da execução.

    Isolada de :func:`evaluate_engine` para poder ser reutilizada por um executor paralelo
    (um processo por corrida), já que ``RunMetrics`` é serializável.
    """
    start = _time.perf_counter()
    result = engine.generate(problem)
    seconds = _time.perf_counter() - start

    hard = hard_violations(result.timetable, problem)
    soft = soft_violations(result.timetable, problem)
    soft_by_component: dict[str, float] = {}
    for violation in soft:
        soft_by_component[violation.constraint_id] = (
            soft_by_component.get(violation.constraint_id, 0.0) + violation.penalty
        )

    return RunMetrics(
        engine=name,
        seed=seed,
        config=config,
        seconds=seconds,
        placed=result.placed,
        total=len(problem.events),
        hard_total=len(hard),
        soft_total=sum(v.penalty for v in soft),
        h_by_type=Counter(v.constraint_id for v in hard),
        soft_by_component=soft_by_component,
        unplaced_ids=tuple(result.unplaced),
    )


def evaluate_engine(
    name: str,
    factory: EngineFactory,
    problem: Problem,
    *,
    seeds: Sequence[int] = (42,),
    config: str = "",
) -> EngineReport:
    """Corre o motor de ``factory`` uma vez por *seed* sobre ``problem`` e agrega as métricas."""
    metrics = [
        measure_run(name, factory(seed), problem, seed=seed, config=config) for seed in seeds
    ]
    return EngineReport(name=name, runs=tuple(metrics))


def compare(
    problem: Problem,
    engines: Mapping[str, EngineFactory],
    *,
    seeds: Sequence[int] = (42,),
    config: str = "",
) -> list[EngineReport]:
    """Compara vários motores sobre a mesma instância, pela ordem dada, com as mesmas seeds."""
    return [
        evaluate_engine(name, factory, problem, seeds=seeds, config=config)
        for name, factory in engines.items()
    ]


def csv_header() -> list[str]:
    """Cabeçalho do CSV: uma coluna por restrição (H1–H9, S1–S5), estável entre corridas."""
    return [
        "engine",
        "seed",
        "config",
        "seconds",
        "placed",
        "total",
        "placement_rate",
        "hard_total",
        "hard_valid",
        "feasible",
        "soft_total",
        "soft_per_placed",
        *_HARD_IDS,
        *_SOFT_IDS,
        "unplaced_ids",
    ]


def csv_row(run: RunMetrics) -> list[object]:
    """Uma linha de CSV para uma execução, com as violações desagregadas por restrição."""
    return [
        run.engine,
        run.seed,
        run.config,
        f"{run.seconds:.3f}",
        run.placed,
        run.total,
        f"{run.placement_rate:.4f}",
        run.hard_total,
        int(run.hard_valid),
        int(run.feasible),
        f"{run.soft_total:.3f}",
        "" if run.soft_per_placed is None else f"{run.soft_per_placed:.4f}",
        *(run.h_by_type.get(hid, 0) for hid in _HARD_IDS),
        *(f"{run.soft_by_component.get(sid, 0.0):.3f}" for sid in _SOFT_IDS),
        " ".join(run.unplaced_ids),
    ]


def write_runs_csv(path: str | Path, reports: Iterable[EngineReport]) -> int:
    """Escreve uma linha por execução de todos os motores. Devolve o nº de linhas escritas."""
    rows = 0
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(csv_header())
        for report in reports:
            for run in report.runs:
                writer.writerow(csv_row(run))
                rows += 1
    return rows
