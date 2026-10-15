"""Port outbound: repositório de versões de horários (persistência de soluções).

Cada horário é guardado como uma *versão* com metadados (tipo, métricas, momento) e uma
ligação opcional ao pai, formando a árvore de versões e cenários "e-se". Abstrai o
armazenamento concreto (MySQL, SQLite...).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from horarios.domain.model import Timetable
from horarios.domain.services.scenario import ScenarioChange


@dataclass(frozen=True)
class StoredChange:
    """Uma alteração de cenário persistida, com o seu id."""

    id: int
    change: ScenarioChange


@dataclass(frozen=True)
class VersionMeta:
    """Metadados de uma versão de horário (tudo menos as colocações)."""

    id: int
    problem_id: int
    parent_id: int | None
    name: str | None
    kind: str
    created_at: datetime
    hard_violations: int | None
    soft_penalty: float | None
    placed: int | None
    total_events: int | None
    observacoes: str | None = None


class TimetableRepository(Protocol):
    """Guarda, recarrega e lista versões de horários de uma instância."""

    def save(
        self,
        problem_id: int,
        timetable: Timetable,
        *,
        name: str | None = None,
        kind: str = "generated",
        parent_id: int | None = None,
        hard_violations: int | None = None,
        soft_penalty: float | None = None,
        placed: int | None = None,
        total_events: int | None = None,
    ) -> int:
        """Persiste uma versão (metadados + colocações) e devolve o seu id."""
        ...

    def load(self, timetable_id: int) -> Timetable:
        """Reconstrói o horário (colocações) de uma versão."""
        ...

    def get_meta(self, timetable_id: int) -> VersionMeta:
        """Metadados de uma versão."""
        ...

    def list_versions(self, problem_id: int) -> list[VersionMeta]:
        """Metadados de todas as versões de uma instância (mais recentes primeiro)."""
        ...

    def delete(self, timetable_id: int) -> None:
        """Remove uma versão e as suas colocações."""
        ...

    def set_observacoes(self, timetable_id: int, observacoes: str | None) -> None:
        """Define o texto de observações de uma versão."""
        ...

    def replace_assignments(
        self,
        timetable_id: int,
        timetable: Timetable,
        *,
        hard_violations: int | None = None,
        soft_penalty: float | None = None,
        placed: int | None = None,
        total_events: int | None = None,
    ) -> None:
        """Substitui as colocações e métricas de uma versão (ex.: re-resolver um cenário)."""
        ...

    def add_change(self, timetable_id: int, change: ScenarioChange) -> int:
        """Adiciona uma alteração de cenário a uma versão; devolve o seu id."""
        ...

    def list_changes(self, timetable_id: int) -> list[StoredChange]:
        """Alterações de cenário de uma versão."""
        ...

    def delete_change(self, change_id: int) -> None:
        """Remove uma alteração de cenário."""
        ...
