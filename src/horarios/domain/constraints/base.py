"""Abstração central da camada de restrições.

Uma ``Constraint`` avalia um ``Timetable`` no contexto de um ``Problem`` e devolve
zero ou mais ``Violation``. As restrições *hard* inviabilizam o horário; as *soft*
penalizam a função objetivo. Cada ``Violation`` carrega a mensagem e os elementos
envolvidos — matéria-prima para a camada de explicabilidade (raciocínio contrafactual).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from horarios.domain.model import Problem, Timetable


class Severity(StrEnum):
    """Natureza de uma restrição: inviabiliza (*hard*) ou penaliza (*soft*)."""

    HARD = "hard"
    SOFT = "soft"


class Violation(BaseModel):
    """Uma instância concreta de incumprimento de uma restrição."""

    model_config = ConfigDict(frozen=True)

    constraint_id: str
    severity: Severity
    message: str
    penalty: float = 0.0
    """Custo somado à função objetivo (relevante para restrições *soft*)."""
    involved: tuple[str, ...] = ()
    """Ids dos elementos envolvidos (eventos, salas, docentes) — usado na explicabilidade."""


class Constraint(ABC):
    """Regra do horário. Subclasses definem ``id``, ``severity`` e ``evaluate``."""

    id: str
    severity: Severity

    @abstractmethod
    def evaluate(self, timetable: Timetable, problem: Problem) -> list[Violation]:
        """Lista as violações desta restrição no horário dado."""
        raise NotImplementedError

    @property
    def is_hard(self) -> bool:
        return self.severity is Severity.HARD
