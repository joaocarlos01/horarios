"""Testa a semeadura da tipologia de horas (idempotente), via SQLite em memória."""

from __future__ import annotations

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from horarios.adapters.outbound.persistence.sql.models import Base, LectureType
from horarios.adapters.outbound.persistence.sql.seed import seed_lecture_types


def test_seed_lecture_types_is_idempotent() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)

    with factory() as session:
        assert seed_lecture_types(session) == 4  # primeira vez insere os 4
        assert seed_lecture_types(session) == 0  # segunda vez não duplica

    with factory() as session:
        codes = set(session.scalars(select(LectureType.code)).all())

    assert codes == {"T", "TP", "P", "PL"}
