"""Port outbound: repositório de utilizadores (autenticação)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class UserAccount:
    id: int
    username: str
    password_hash: str
    role: str


class UserRepository(Protocol):
    """Acesso a contas de utilizador para autenticação."""

    def get_by_username(self, username: str) -> UserAccount | None: ...

    def create(self, username: str, password_hash: str, role: str = "admin") -> int: ...

    def count(self) -> int: ...
