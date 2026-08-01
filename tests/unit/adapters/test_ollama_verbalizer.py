"""Testes do verbalizador Ollama (com cliente falso) e da factory."""

from __future__ import annotations

import pytest

from horarios.adapters.outbound.llm.factory import make_verbalizer
from horarios.adapters.outbound.llm.ollama_verbalizer import OllamaVerbalizer
from horarios.adapters.outbound.llm.template_verbalizer import TemplateVerbalizer
from horarios.domain.services.explanation import ConstraintBreakdown, Diagnosis, UnplacedReason


def _diagnosis() -> Diagnosis:
    return Diagnosis(
        total_events=10,
        placed=8,
        hard_violations=0,
        soft_total=5.0,
        soft_breakdown=(ConstraintBreakdown("S1", "Preferências de docentes", 3, 3.0),),
        unplaced_reasons=(UnplacedReason("c1", "Redes", "docente_ocupado", "detalhe", "sugestão"),),
    )


def test_uses_llm_response_when_available() -> None:
    verb = OllamaVerbalizer(generate=lambda _prompt: "Resposta natural do modelo.")
    assert verb.diagnosis(_diagnosis()) == "Resposta natural do modelo."


def test_falls_back_to_template_on_error() -> None:
    def boom(_prompt: str) -> str:
        raise ConnectionError("Ollama em baixo")

    verb = OllamaVerbalizer(generate=boom)
    result = verb.diagnosis(_diagnosis())
    # O fallback é o texto determinístico do template.
    assert result == TemplateVerbalizer().diagnosis(_diagnosis())
    assert "viável" in result


def test_falls_back_on_empty_response() -> None:
    verb = OllamaVerbalizer(generate=lambda _prompt: "   ")
    assert verb.diagnosis(_diagnosis()) == TemplateVerbalizer().diagnosis(_diagnosis())


def test_factory_default_is_template(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VERBALIZER", raising=False)
    assert isinstance(make_verbalizer(), TemplateVerbalizer)


def test_factory_ollama_when_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VERBALIZER", "ollama")
    assert isinstance(make_verbalizer(), OllamaVerbalizer)
