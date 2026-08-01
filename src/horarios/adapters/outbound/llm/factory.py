"""Escolha do verbalizador (determinístico vs LLM) por configuração.

A variável de ambiente ``VERBALIZER`` controla qual usar:
- ``template`` (por omissão): determinístico, instantâneo, sem dependências.
- ``ollama``: LLM local (Ollama), com fallback automático para o template.
"""

from __future__ import annotations

import os

from horarios.adapters.outbound.llm.template_verbalizer import TemplateVerbalizer
from horarios.application.ports.outbound.verbalizer import Verbalizer


def make_verbalizer() -> Verbalizer:
    if os.environ.get("VERBALIZER", "template").lower() == "ollama":
        from horarios.adapters.outbound.llm.ollama_verbalizer import OllamaVerbalizer

        return OllamaVerbalizer(fallback=TemplateVerbalizer())
    return TemplateVerbalizer()
