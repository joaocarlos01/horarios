"""Cliente mínimo para o Ollama local, partilhado pelos adapters de LLM.

Isola a chamada HTTP à API ``/api/generate`` do Ollama, para ser reutilizada pelos engines
de geração de horários por LLM (direto e code-gen). Tal como no verbalizador, envia
``think: false`` — gemma é um modelo de raciocínio e, sem isto, gastaria os tokens a "pensar".
"""

from __future__ import annotations

import json
import os
import urllib.request


def ollama_generate(
    prompt: str,
    *,
    model: str | None = None,
    base_url: str | None = None,
    system: str | None = None,
    timeout: float = 180.0,
    temperature: float = 0.0,
    num_predict: int = 2048,
    num_ctx: int = 8192,
) -> str:
    """Chama o modelo local e devolve o texto gerado (``response``).

    ``num_ctx`` é crítico: o default do Ollama (2048) trunca prompts+saídas maiores (ex.: um
    script OR-Tools completo), devolvendo ``done_reason=length``. Alargamos a janela para caber
    a instância no prompt e o código na resposta.
    """
    model = model or os.environ.get("OLLAMA_MODEL", "gemma4:latest")
    base_url = base_url or os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
    payload: dict[str, object] = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "think": False,
        "keep_alive": "10m",
        "options": {"temperature": temperature, "num_predict": num_predict, "num_ctx": num_ctx},
    }
    if system is not None:
        payload["system"] = system
    request = urllib.request.Request(
        f"{base_url}/api/generate",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.load(response)
    return str(data.get("response", ""))
