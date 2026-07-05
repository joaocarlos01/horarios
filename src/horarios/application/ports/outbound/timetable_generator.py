"""Port outbound: motor de geração de horários.

Abstrai o algoritmo (greedy, meta-heurística...). O resultado inclui o horário produzido e
os eventos que não foi possível colocar, para diagnóstico e para as iterações de melhoria.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from horarios.domain.model import Problem, Timetable


@dataclass(frozen=True)
class GenerationResult:
    """Resultado de uma geração: o horário e os eventos não colocados."""

    timetable: Timetable
    unplaced: tuple[str, ...] = field(default_factory=tuple)

    @property
    def placed(self) -> int:
        return len(self.timetable)


class TimetableGenerator(Protocol):
    """Produz um ``Timetable`` a partir de um ``Problem``."""

    def generate(self, problem: Problem) -> GenerationResult:
        """Gera um horário (idealmente viável) para a instância dada."""
        ...
