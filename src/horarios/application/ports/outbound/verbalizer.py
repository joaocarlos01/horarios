"""Port outbound: verbalizador de explicações.

Converte as explicações **estruturadas** (produzidas pela camada de explicabilidade) em texto
em linguagem natural. O adapter determinístico usa templates; um futuro adapter de LLM (Ollama,
Claude...) implementará o mesmo protocolo, sem alterar o domínio nem o assistente. É a
concretização do princípio do paper: o LLM (ou o template) **medeia linguisticamente**, não
otimiza nem decide.
"""

from __future__ import annotations

from typing import Protocol

from horarios.domain.services.explanation import (
    AssignmentExplanation,
    Diagnosis,
    FreeRequestExplanation,
    UnplacedReason,
)


class Verbalizer(Protocol):
    """Traduz explicações estruturadas para texto legível."""

    def diagnosis(self, diagnosis: Diagnosis) -> str: ...

    def assignment(self, explanation: AssignmentExplanation) -> str: ...

    def unplaced(self, reason: UnplacedReason) -> str: ...

    def free_request(self, explanation: FreeRequestExplanation) -> str: ...
