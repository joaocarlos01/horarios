"""Semeadura de dados de referência na base de dados.

Por agora, a **tipologia de horas** (T, TP, P, PL) — os quatro tipos institucionais. A operação é
**idempotente**: só insere os que faltam, pelo que pode ser corrida em segurança numa BD existente.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from horarios.adapters.outbound.persistence.sql.models import LectureType

DEFAULT_LECTURE_TYPES: tuple[tuple[str, str], ...] = (
    ("T", "Teórica"),
    ("TP", "Teórico-Prática"),
    ("P", "Prática"),
    ("PL", "Prática Laboratorial"),
)


def seed_lecture_types(session: Session) -> int:
    """Insere os tipos de aula em falta. Devolve o número de tipos novos inseridos."""
    existing = set(session.scalars(select(LectureType.code)).all())
    inserted = 0
    for code, name in DEFAULT_LECTURE_TYPES:
        if code not in existing:
            session.add(LectureType(code=code, name=name))
            inserted += 1
    session.commit()
    return inserted
