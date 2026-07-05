"""Port outbound: repositório de instâncias do problema (persistência).

Abstrai o armazenamento (MySQL, SQLite...). Permite guardar e recarregar uma instância
completa, para a página de configuração poder editar os dados e persistir.
"""

from __future__ import annotations

from typing import Protocol

from horarios.domain.model import Problem


class ProblemRepository(Protocol):
    """Guarda e recarrega instâncias do problema."""

    def save(self, name: str, problem: Problem) -> int:
        """Persiste a instância e devolve o seu id."""
        ...

    def load(self, problem_id: int) -> Problem:
        """Reconstrói a instância a partir do armazenamento."""
        ...

    def list_problems(self) -> list[tuple[int, str]]:
        """Lista (id, nome) das instâncias guardadas."""
        ...
