"""Verbalizador por LLM local (Ollama) — Iteração 4 (integração da IA na explicabilidade).

Implementa o port ``Verbalizer`` chamando um modelo local via Ollama (ex.: gemma4). Recebe as
explicações **estruturadas** da camada XAI e pede ao modelo para as pôr em português natural,
com instruções firmes: usar apenas os factos fornecidos, não inventar nem gerar horários — o
LLM **medeia linguisticamente**, coerente com a framework do paper.

Robusto por design: qualquer falha (Ollama em baixo, timeout, resposta vazia) recorre ao
verbalizador determinístico (``TemplateVerbalizer``), garantindo que o sistema responde sempre.
"""

from __future__ import annotations

import json
import os
import urllib.request
from collections.abc import Callable

from horarios.adapters.outbound.llm.template_verbalizer import TemplateVerbalizer
from horarios.application.ports.outbound.verbalizer import Verbalizer
from horarios.domain.services.explanation import (
    AssignmentExplanation,
    Diagnosis,
    FreeRequestExplanation,
    UnplacedReason,
)

_SYSTEM = (
    "És um assistente de horários académicos. Explicas as decisões em português de Portugal, "
    "de forma clara, natural e concisa (2 a 4 frases). Usa APENAS os factos fornecidos: não "
    "inventes dados, não geres horários, não faças cálculos novos. Fala diretamente com o utilizador."
)


class OllamaVerbalizer:
    """Adapter de verbalização por LLM local (Ollama), com fallback determinístico."""

    def __init__(
        self,
        *,
        model: str | None = None,
        base_url: str | None = None,
        fallback: Verbalizer | None = None,
        timeout: float = 90.0,
        generate: Callable[[str], str] | None = None,
    ) -> None:
        self._model = model or os.environ.get("OLLAMA_MODEL", "gemma4:latest")
        self._base_url = base_url or os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
        self._fallback: Verbalizer = fallback or TemplateVerbalizer()
        self._timeout = timeout
        self._generate = generate or self._ollama_generate

    def _ollama_generate(self, prompt: str) -> str:
        payload = {
            "model": self._model,
            "system": _SYSTEM,
            "prompt": prompt,
            "stream": False,
            "think": False,  # gemma4 é um modelo de raciocínio; sem isto gasta os tokens a "pensar"
            "keep_alive": "10m",
            "options": {"temperature": 0.2, "num_predict": 256},
        }
        request = urllib.request.Request(
            f"{self._base_url}/api/generate",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=self._timeout) as response:
            data = json.load(response)
        return str(data.get("response", ""))

    def _run(self, prompt: str, fallback_text: str) -> str:
        try:
            text = self._generate(prompt)
        except Exception:
            return fallback_text
        return text.strip() if text.strip() else fallback_text

    def diagnosis(self, diagnosis: Diagnosis) -> str:
        return self._run(
            "Explica ao utilizador o estado do horário, com base nestes dados:\n"
            + _diagnosis_facts(diagnosis),
            self._fallback.diagnosis(diagnosis),
        )

    def assignment(self, explanation: AssignmentExplanation) -> str:
        if not explanation.placed:
            return self._fallback.assignment(explanation)
        facts = (
            f"- Colocação: {explanation.detail}\n"
            f"- Regras rígidas respeitadas: {'; '.join(explanation.satisfies)}\n"
            f"- Compromissos de qualidade: {'; '.join(explanation.trade_offs)}"
        )
        return self._run(
            "Justifica ao utilizador porque esta aula ficou neste horário e sala:\n" + facts,
            self._fallback.assignment(explanation),
        )

    def unplaced(self, reason: UnplacedReason) -> str:
        facts = (
            f"- Aula: {reason.course_name}\n"
            f"- Motivo: {reason.detail}\n"
            f"- Relaxação sugerida: {reason.suggestion}"
        )
        return self._run(
            "Explica ao utilizador porque esta aula não foi colocada e o que ajudaria:\n" + facts,
            self._fallback.unplaced(reason),
        )

    def free_request(self, explanation: FreeRequestExplanation) -> str:
        blockers = "; ".join(f"{b.course_name} ({b.note})" for b in explanation.blockers)
        facts = (
            f"- Pedido: libertar {explanation.window} da {explanation.resource}\n"
            f"- Possível: {'sim' if explanation.feasible else 'não'}\n"
            f"- Aulas que ocupam essa janela: {blockers or 'nenhuma'}"
        )
        return self._run(
            "Responde ao utilizador sobre este pedido de libertar um horário:\n" + facts,
            self._fallback.free_request(explanation),
        )


def _diagnosis_facts(diagnosis: Diagnosis) -> str:
    viavel = "sim" if diagnosis.hard_violations == 0 else "não"
    linhas = [
        f"- Viável: {viavel} ({diagnosis.hard_violations} violações rígidas)",
        f"- Aulas colocadas: {diagnosis.placed} de {diagnosis.total_events}",
        f"- Penalização de qualidade total: {diagnosis.soft_total:.0f}",
    ]
    for item in diagnosis.soft_breakdown:
        linhas.append(f"- {item.description}: {item.penalty:.0f} ({item.count} ocorrências)")
    if diagnosis.unplaced_reasons:
        motivos = ", ".join(sorted({u.reason for u in diagnosis.unplaced_reasons}))
        linhas.append(
            f"- Aulas por colocar: {len(diagnosis.unplaced_reasons)} (motivos: {motivos})"
        )
    return "\n".join(linhas)
