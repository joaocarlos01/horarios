"""Assistente com tool-calling (B4b): o LLM escolhe ferramentas; o código executa.

Conduz um ciclo com o Ollama (``/api/chat`` + ``tools``): as ferramentas de **leitura**
executam e realimentam o modelo com factos; quando o modelo invoca uma de **escrita**, esta
**não** é executada — é devolvida como *ação proposta* para o utilizador confirmar.

Robusto por design: qualquer falha (Ollama em baixo, modelo sem suporte a tools, resposta
inesperada) recorre ao assistente determinístico existente, garantindo resposta sempre.
"""

from __future__ import annotations

import json
import os
import urllib.request
from collections.abc import Callable
from typing import Any

from horarios.adapters.inbound.web.agent_tools import ToolExecutor, is_write, tool_schemas
from horarios.adapters.inbound.web.schemas import AgentReplyDTO, ProposedActionDTO
from horarios.application.use_cases.assistant import Assistant

_SYSTEM = (
    "És um assistente de horários académicos que ATUA exclusivamente através de ferramentas. "
    "NUNCA te apresentes, NUNCA listes menus de opções e NUNCA peças esclarecimentos genéricos. "
    "Para QUALQUER pedido, a tua PRIMEIRA ação é chamar uma ferramenta:\n"
    "- para inspecionar: get_diagnosis, describe_timetable, list_versions;\n"
    "- para alterar: move_event, unassign_event, swap_events, branch_scenario, "
    "add_scenario_change, resolve_scenario, save_version.\n"
    "Usa describe_timetable para obteres os ids reais de eventos e os códigos de salas antes de "
    "propores mudanças — nunca os inventes. As ferramentas de escrita são PROPOSTAS que o "
    "utilizador confirma. Depois de teres os factos de uma ferramenta, responde em português de "
    "Portugal, curto e direto."
)

_DESCRIPTIONS: dict[str, Callable[[dict[str, Any]], str]] = {
    "move_event": lambda a: (
        f"Mover {a.get('event_id')} para o dia {a.get('day')} às {a.get('start')} "
        f"(sala {a.get('room_id')})."
    ),
    "unassign_event": lambda a: f"Remover {a.get('event_id')} do horário.",
    "swap_events": lambda a: f"Trocar {a.get('event_a')} com {a.get('event_b')}.",
    "save_version": lambda a: f"Guardar versão «{a.get('name') or 'sem nome'}».",
    "branch_scenario": lambda a: f"Ramificar a versão {a.get('version_id')} num cenário.",
    "add_scenario_change": lambda a: (
        f"Marcar {a.get('target')} indisponível no dia {a.get('day')} "
        f"das {a.get('start')} às {a.get('end')}."
    ),
    "resolve_scenario": lambda a: f"Re-resolver o cenário {a.get('version_id')}.",
}


def _describe(name: str, args: dict[str, Any]) -> str:
    maker = _DESCRIPTIONS.get(name)
    return maker(args) if maker else f"{name}({args})"


_TOOL_NAMES: frozenset[str] = frozenset(s["function"]["name"] for s in tool_schemas())


def _json_candidates(text: str) -> list[str]:
    """Substrings com chavetas equilibradas, uma por cada '{' do texto."""
    out: list[str] = []
    for start in (i for i, ch in enumerate(text) if ch == "{"):
        depth = 0
        for end in range(start, len(text)):
            if text[end] == "{":
                depth += 1
            elif text[end] == "}":
                depth -= 1
                if depth == 0:
                    out.append(text[start : end + 1])
                    break
    return out


def _strip_json(text: str) -> str:
    """Remove do texto os objetos JSON de topo (ex.: a chamada de ferramenta emitida como texto)."""
    out = text
    # Remove os candidatos mais longos primeiro para não deixar fragmentos aninhados.
    for candidate in sorted(_json_candidates(text), key=len, reverse=True):
        out = out.replace(candidate, "")
    return out


def _extract_tool_call(content: str) -> tuple[str, dict[str, Any]] | None:
    """Alguns modelos (ex.: qwen) emitem a chamada como TEXTO em vez de ``tool_calls``.

    Procura um objeto JSON ``{"name": ..., "arguments": {...}}`` no conteúdo e extrai-o.
    """
    for candidate in _json_candidates(content):
        try:
            obj = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and "name" in obj:
            raw = obj.get("arguments")
            if raw is None:
                raw = obj.get("parameters", {})
            if isinstance(raw, str):
                try:
                    raw = json.loads(raw)
                except json.JSONDecodeError:
                    raw = {}
            args = dict(raw) if isinstance(raw, dict) else {}
            return str(obj["name"]), args
    return None


def _parse_call(tool_call: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    fn = tool_call.get("function", {})
    name = str(fn.get("name", ""))
    raw = fn.get("arguments", {})
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw) if raw.strip() else {}
        except json.JSONDecodeError:
            parsed = {}
    else:
        parsed = raw
    args = dict(parsed) if isinstance(parsed, dict) else {}
    return name, args


class OllamaAgent:
    """Ciclo de tool-calling sobre a sessão, com fallback determinístico."""

    def __init__(
        self,
        executor: ToolExecutor,
        fallback: Assistant,
        *,
        model: str | None = None,
        base_url: str | None = None,
        timeout: float = 90.0,
        max_steps: int = 4,
        chat: Callable[[list[dict[str, Any]]], dict[str, Any]] | None = None,
    ) -> None:
        self._executor = executor
        self._fallback = fallback
        self._model = model or os.environ.get(
            "OLLAMA_AGENT_MODEL", os.environ.get("OLLAMA_MODEL", "qwen2.5-coder:7b")
        )
        self._base_url = base_url or os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
        self._timeout = timeout
        self._max_steps = max_steps
        self._chat = chat or self._ollama_chat

    def chat(self, question: str) -> AgentReplyDTO:
        try:
            return self._run(question)
        except Exception:
            return AgentReplyDTO(answer=self._fallback.ask(question), proposed_actions=[])

    def _run(self, question: str) -> AgentReplyDTO:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": question},
        ]
        for _ in range(self._max_steps):
            message = self._chat(messages).get("message", {})
            tool_calls = message.get("tool_calls") or []
            content = str(message.get("content", ""))
            if not tool_calls:
                # Modelos que emitem a chamada como texto (ex.: qwen): tenta extraí-la.
                extracted = _extract_tool_call(content)
                if extracted is not None and extracted[0] in _TOOL_NAMES:
                    tool_calls = [{"function": {"name": extracted[0], "arguments": extracted[1]}}]
                else:
                    return AgentReplyDTO(answer=content.strip() or "Não tenho uma resposta.")

            calls = [_parse_call(tc) for tc in tool_calls]
            writes = [(n, a) for n, a in calls if is_write(n)]
            if writes:
                proposed = [
                    ProposedActionDTO(tool=n, args=a, description=_describe(n, a)) for n, a in writes
                ]
                # Remove o JSON cru da chamada (modelos que a emitem como texto) do que se mostra.
                cleaned = _strip_json(content).strip()
                answer = cleaned or ("Proponho: " + "; ".join(p.description for p in proposed))
                return AgentReplyDTO(answer=answer, proposed_actions=proposed)

            messages.append(message)
            for name, args in calls:  # aqui só há ferramentas de leitura
                result = self._safe_execute(name, args)
                payload = json.dumps(result, ensure_ascii=False)
                if len(payload) > 3000:  # evita sobrecarregar modelos pequenos
                    payload = payload[:3000] + "… (resultado truncado)"
                messages.append({"role": "tool", "tool_name": name, "content": payload})
        return AgentReplyDTO(answer="Não consegui concluir o pedido com as ferramentas disponíveis.")

    def _safe_execute(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        try:
            return self._executor.execute(name, args)
        except Exception as exc:  # noqa: BLE001 — o erro é realimentado ao modelo
            return {"error": str(getattr(exc, "detail", exc))}

    def _ollama_chat(self, messages: list[dict[str, Any]]) -> dict[str, Any]:
        payload = {
            "model": self._model,
            "messages": messages,
            "tools": tool_schemas(),
            "stream": False,
            "think": False,
            "keep_alive": "10m",
            "options": {"temperature": 0.1, "num_ctx": 16384},
        }
        request = urllib.request.Request(
            f"{self._base_url}/api/chat",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=self._timeout) as response:
            result: dict[str, Any] = json.load(response)
        return result
