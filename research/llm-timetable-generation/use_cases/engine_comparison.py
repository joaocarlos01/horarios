"""Comparação de motores de geração de horários (estudo Greedy+SA vs Engine A vs Engine B).

Executa cada motor (qualquer ``TimetableGenerator``) sobre a mesma instância, N vezes, e recolhe
métricas comparáveis: viabilidade (violações hard = 0 **e** todos os eventos colocados),
penalização soft, eventos colocados e tempo de execução. É a base do capítulo de resultados.
"""

from __future__ import annotations

import time as _time
from collections.abc import Mapping
from dataclasses import dataclass

from horarios.application.ports.outbound.timetable_generator import TimetableGenerator
from horarios.domain.model import Problem
from horarios.domain.services.evaluation import hard_violations, soft_penalty


@dataclass(frozen=True)
class RunMetrics:
    """Métricas de uma execução de um motor."""

    seconds: float
    placed: int
    total: int
    hard_violations: int
    soft_penalty: float

    @property
    def feasible(self) -> bool:
        """Viável = sem violações hard e com todos os eventos colocados."""
        return self.hard_violations == 0 and self.placed == self.total


@dataclass(frozen=True)
class EngineReport:
    """Agregado das execuções de um motor."""

    name: str
    runs: tuple[RunMetrics, ...]

    @property
    def feasibility_rate(self) -> float:
        return sum(r.feasible for r in self.runs) / len(self.runs) if self.runs else 0.0

    @property
    def mean_seconds(self) -> float:
        return sum(r.seconds for r in self.runs) / len(self.runs) if self.runs else 0.0

    @property
    def mean_placed(self) -> float:
        return sum(r.placed for r in self.runs) / len(self.runs) if self.runs else 0.0

    @property
    def best_soft(self) -> float | None:
        """Menor penalização soft entre as execuções viáveis (``None`` se nenhuma o for)."""
        feasible = [r.soft_penalty for r in self.runs if r.feasible]
        return min(feasible) if feasible else None

    @property
    def mean_soft(self) -> float | None:
        feasible = [r.soft_penalty for r in self.runs if r.feasible]
        return sum(feasible) / len(feasible) if feasible else None


def evaluate_engine(
    name: str, engine: TimetableGenerator, problem: Problem, *, runs: int = 1
) -> EngineReport:
    """Corre ``engine`` ``runs`` vezes sobre ``problem`` e devolve as métricas agregadas."""
    total = len(problem.events)
    metrics: list[RunMetrics] = []
    for _ in range(runs):
        start = _time.perf_counter()
        result = engine.generate(problem)
        seconds = _time.perf_counter() - start
        metrics.append(
            RunMetrics(
                seconds=seconds,
                placed=result.placed,
                total=total,
                hard_violations=len(hard_violations(result.timetable, problem)),
                soft_penalty=soft_penalty(result.timetable, problem),
            )
        )
    return EngineReport(name=name, runs=tuple(metrics))


def compare(
    problem: Problem, engines: Mapping[str, TimetableGenerator], *, runs: int = 1
) -> list[EngineReport]:
    """Compara vários motores sobre a mesma instância, pela ordem dada."""
    return [evaluate_engine(name, engine, problem, runs=runs) for name, engine in engines.items()]
