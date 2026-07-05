"""Repositório SQL de utilizadores (implementa ``UserRepository``)."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from horarios.adapters.outbound.persistence.sql import models
from horarios.application.ports.outbound.user_repository import UserAccount


class SqlUserRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def get_by_username(self, username: str) -> UserAccount | None:
        with self._session_factory() as session:
            row = session.scalars(
                select(models.User).where(models.User.username == username)
            ).first()
            if row is None:
                return None
            return UserAccount(
                id=row.id, username=row.username, password_hash=row.password_hash, role=row.role
            )

    def create(self, username: str, password_hash: str, role: str = "admin") -> int:
        with self._session_factory() as session:
            row = models.User(username=username, password_hash=password_hash, role=role)
            session.add(row)
            session.commit()
            return row.id

    def count(self) -> int:
        with self._session_factory() as session:
            return int(session.scalar(select(func.count()).select_from(models.User)) or 0)
