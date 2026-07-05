"""Port outbound: fonte de instâncias do problema (``Problem``).

Abstrai a origem dos dados (Excel, BD, API...). Os use cases dependem deste protocolo,
não de um adapter concreto — as setas de import apontam para dentro (RNF-1/RNF-2).
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from horarios.domain.model import Problem


class ProblemImporter(Protocol):
    """Constrói um ``Problem`` a partir de uma fonte externa."""

    def import_problem(self, source: Path) -> Problem:
        """Lê ``source`` e devolve o ``Problem`` correspondente.

        Deve levantar ``ValueError`` se os dados forem inconsistentes (ex.: referências
        cruzadas inválidas).
        """
        ...
