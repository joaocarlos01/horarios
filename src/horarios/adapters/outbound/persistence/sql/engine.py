"""Fábrica de engine/sessão SQLAlchemy.

A URL vem de ``DATABASE_URL`` (ex.: ``mysql+pymysql://root:pass@localhost/bd_horarios``).
Nos testes injeta-se uma URL SQLite em memória.
"""

from __future__ import annotations

import os

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

DEFAULT_URL = "mysql+pymysql://root@localhost/bd_horarios"


def make_engine(url: str | None = None) -> Engine:
    return create_engine(url or os.environ.get("DATABASE_URL", DEFAULT_URL), future=True)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, future=True)
