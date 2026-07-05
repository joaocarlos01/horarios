"""Unidades curriculares (``Course``) e sessões a agendar (``Event``).

Um ``Course`` descreve uma disciplina de um curso/ano, com docente, turma(s) e número
de sessões semanais. Cada sessão dá origem a um ``Event`` — a unidade atómica que o
motor de otimização coloca num par (slot, sala).
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Course(BaseModel):
    """Disciplina de um curso/ano, lecionada por um docente a uma ou mais turmas."""

    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    programme: str
    """Curso a que pertence (ex.: ``WDM``, ``GE``, ``MIA``)."""
    year: int | None = None
    instructor_id: str
    group_ids: tuple[str, ...]
    weekly_sessions: int = Field(default=1, ge=1)
    session_minutes: int = Field(default=60, gt=0)
    """Duração de cada sessão, em minutos (usada pelo gerador para construir os slots)."""
    online: bool = False
    """Se ``True``, as sessões decorrem em sala virtual (não competem por salas físicas)."""
    required_features: frozenset[str] = frozenset()
    """Features que a sala tem de oferecer (ex.: ``laboratorio``)."""


class Event(BaseModel):
    """Uma sessão concreta de um ``Course`` a ser agendada."""

    model_config = ConfigDict(frozen=True)

    id: str
    course_id: str
