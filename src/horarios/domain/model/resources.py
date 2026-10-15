"""Entidades de recurso: salas, docentes e turmas.

Recursos partilhados pelos quais os eventos competem. Imutáveis: qualquer alteração
produz uma nova instância (favorece reprodutibilidade e raciocínio sobre estado).
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from horarios.domain.model.time import TimeSlot


class Room(BaseModel):
    """Espaço físico (ou virtual) onde um evento pode decorrer."""

    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    capacity: int = Field(gt=0)
    features: frozenset[str] = frozenset()
    is_virtual: bool = False
    """Salas virtuais (ex.: ``Teams``) não impõem restrição de capacidade física."""
    unavailability: frozenset[TimeSlot] = frozenset()
    """Slots em que a sala não pode ser usada (restrição hard H8) — ex.: cenários "e-se"."""


class Instructor(BaseModel):
    """Docente que leciona eventos."""

    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    active: bool = True
    """Se ``False``, o docente está excluído da atribuição: os eventos que lhe estariam
    atribuídos são tratados como "a contratar" (sem H1/H5), tal como um docente em falta."""
    category: str | None = None
    """Vínculo do docente (ex.: ``quadro``, ``contratado``). Informativo — sem efeito no motor."""
    unavailability: frozenset[TimeSlot] = frozenset()
    """Slots em que o docente não pode lecionar (restrição hard H5)."""
    preferences: frozenset[TimeSlot] = frozenset()
    """Slots preferidos do docente; lecionar fora deles é penalizado (restrição soft S1)."""


class StudentGroup(BaseModel):
    """Turma: cohort de alunos identificado por curso + ano + turno.

    A dimensão (``size``) é, no instance inicial, simulada — não consta do ficheiro
    de origem.
    """

    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    size: int = Field(gt=0)
