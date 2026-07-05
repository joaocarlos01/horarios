"""Port outbound: motor de melhoria (meta-heurística).

A fase de melhoria parte de um horário viável (tipicamente o do gerador construtivo) e
procura reduzir a penalização *soft* e colocar eventos em falta, **sem** introduzir violações
*hard*. O algoritmo concreto (Simulated Annealing, GA...) é um adapter trocável.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from horarios.domain.model import Problem, Timetable


@dataclass(frozen=True)
class OptimizationResult:
    """Resultado da fase de melhoria, com métricas antes/depois para avaliação."""

    timetable: Timetable
    soft_penalty: float
    unplaced: tuple[str, ...] = field(default_factory=tuple)
    iterations: int = 0
    initial_soft_penalty: float = 0.0
    initial_unplaced: int = 0

    @property
    def placed(self) -> int:
        return len(self.timetable)


class TimetableOptimizer(Protocol):
    """Melhora um horário inicial minimizando a penalização soft, mantendo-o viável."""

    def optimize(self, problem: Problem, timetable: Timetable) -> OptimizationResult:
        """Devolve um horário melhorado a partir de ``timetable``."""
        ...
