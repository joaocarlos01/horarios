"""Serviços de avaliação de horários face ao catálogo de restrições."""

from __future__ import annotations

from horarios.domain.constraints import ALL_HARD, ALL_SOFT, Violation
from horarios.domain.model import Problem, Timetable


def hard_violations(timetable: Timetable, problem: Problem) -> list[Violation]:
    """Todas as violações de restrições *hard* no horário (vazio = viável)."""
    violations: list[Violation] = []
    for constraint in ALL_HARD:
        violations.extend(constraint.evaluate(timetable, problem))
    return violations


def soft_violations(timetable: Timetable, problem: Problem) -> list[Violation]:
    """Todas as violações de restrições *soft* no horário."""
    violations: list[Violation] = []
    for constraint in ALL_SOFT:
        violations.extend(constraint.evaluate(timetable, problem))
    return violations


def soft_penalty(timetable: Timetable, problem: Problem) -> float:
    """Penalização soft total — a função objetivo que a fase de melhoria minimiza."""
    return sum(v.penalty for v in soft_violations(timetable, problem))
