"""Ferramentas do assistente (B4a): as operações que o LLM pode invocar.

Cada ferramenta tem um esquema (formato ``tools`` do Ollama/OpenAI) e um executor determinístico
que a mapeia para um método da ``SchedulingSession``. É aqui que assenta o princípio da framework:
o LLM **escolhe** a ferramenta e os argumentos; o **código** é que executa e devolve factos.

As ferramentas de leitura correm de imediato; as de escrita (``write=True``) requerem confirmação
do utilizador antes de executar (decisão de desenho do B4).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException

from horarios.adapters.inbound.web.schemas import ScenarioChangeWrite
from horarios.adapters.inbound.web.session import SchedulingSession

_DAY = {
    "type": "integer",
    "description": (
        "Dia: 1=Segunda, 2=Terça, 3=Quarta, 4=Quinta, 5=Sexta, 6=Sábado, 7=Domingo"
    ),
    "minimum": 1,
    "maximum": 7,
}
_TIME = {"type": "string", "description": "Hora 'HH:MM' (24h)"}


@dataclass(frozen=True)
class ToolSpec:
    """Uma ferramenta invocável pelo assistente."""

    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema dos argumentos
    write: bool  # escrita altera o horário -> requer confirmação


def _obj(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required}


TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec(
        "get_diagnosis",
        "Diagnóstico do horário atual: viabilidade, aulas colocadas, penalização e conflitos.",
        _obj({}, []),
        write=False,
    ),
    ToolSpec(
        "describe_timetable",
        "Lista as sessões do horário de trabalho (id do evento, disciplina, dia, hora, sala, docente).",
        _obj({}, []),
        write=False,
    ),
    ToolSpec(
        "list_versions",
        "Lista as versões guardadas da instância (id, nome, tipo, métricas).",
        _obj({}, []),
        write=False,
    ),
    ToolSpec(
        "move_event",
        "Move um evento para um novo dia/hora/sala. Devolve os conflitos resultantes.",
        _obj(
            {
                "event_id": {"type": "string", "description": "Id do evento (ver describe_timetable)"},
                "day": _DAY,
                "start": _TIME,
                "room_id": {"type": "string", "description": "Código da sala"},
            },
            ["event_id", "day", "start", "room_id"],
        ),
        write=True,
    ),
    ToolSpec(
        "unassign_event",
        "Remove um evento do horário (fica por agendar).",
        _obj({"event_id": {"type": "string"}}, ["event_id"]),
        write=True,
    ),
    ToolSpec(
        "swap_events",
        "Troca as colocações (dia/hora/sala) de dois eventos já agendados.",
        _obj({"event_a": {"type": "string"}, "event_b": {"type": "string"}}, ["event_a", "event_b"]),
        write=True,
    ),
    ToolSpec(
        "save_version",
        "Grava o horário de trabalho atual como uma nova versão.",
        _obj({"name": {"type": "string", "description": "Nome da versão (opcional)"}}, []),
        write=True,
    ),
    ToolSpec(
        "branch_scenario",
        "Ramifica uma versão criando um cenário (filho) e passa a trabalhá-lo.",
        _obj(
            {"version_id": {"type": "integer"}, "name": {"type": "string"}},
            ["version_id"],
        ),
        write=True,
    ),
    ToolSpec(
        "add_scenario_change",
        "Adiciona a um cenário uma indisponibilidade de recurso (sala ou docente) num intervalo de um dia.",
        _obj(
            {
                "version_id": {"type": "integer"},
                "kind": {
                    "type": "string",
                    "enum": ["room_unavailable", "instructor_unavailable"],
                },
                "target": {"type": "string", "description": "Código da sala ou do docente"},
                "day": _DAY,
                "start": _TIME,
                "end": _TIME,
            },
            ["version_id", "kind", "target", "day", "start", "end"],
        ),
        write=True,
    ),
    ToolSpec(
        "resolve_scenario",
        "Re-gera o horário de um cenário aplicando as suas indisponibilidades.",
        _obj(
            {"version_id": {"type": "integer"}, "iterations": {"type": "integer"}},
            ["version_id"],
        ),
        write=True,
    ),
)

WRITE_TOOLS: frozenset[str] = frozenset(t.name for t in TOOLS if t.write)
_BY_NAME: dict[str, ToolSpec] = {t.name: t for t in TOOLS}


def tool_schemas() -> list[dict[str, Any]]:
    """Esquemas das ferramentas no formato ``tools`` do Ollama/OpenAI."""
    return [
        {
            "type": "function",
            "function": {"name": t.name, "description": t.description, "parameters": t.parameters},
        }
        for t in TOOLS
    ]


def is_write(name: str) -> bool:
    return name in WRITE_TOOLS


def _req(args: dict[str, Any], key: str) -> Any:
    value = args.get(key)
    if value is None or value == "":
        raise HTTPException(status_code=400, detail=f"Argumento em falta: {key}")
    return value


def _opt_str(value: Any) -> str | None:
    text = str(value).strip() if value is not None else ""
    return text or None


class ToolExecutor:
    """Executa uma ferramenta contra a sessão de trabalho e devolve um resultado JSON."""

    def __init__(self, session: SchedulingSession) -> None:
        self._session = session

    def execute(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name not in _BY_NAME:
            raise HTTPException(status_code=400, detail=f"Ferramenta desconhecida: {name}")
        s = self._session
        if name == "get_diagnosis":
            return s.diagnosis_dto().model_dump(mode="json")
        if name == "describe_timetable":
            return {"entries": [e.model_dump(mode="json") for e in s.timetable_entries()]}
        if name == "list_versions":
            return {"versions": [v.model_dump(mode="json") for v in s.list_versions()]}
        if name == "move_event":
            result = s.move_event(
                str(_req(args, "event_id")),
                int(_req(args, "day")),
                str(_req(args, "start")),
                str(_req(args, "room_id")),
            )
            return result.model_dump(mode="json")
        if name == "unassign_event":
            return s.unassign_event(str(_req(args, "event_id"))).model_dump(mode="json")
        if name == "swap_events":
            return s.swap_events(
                str(_req(args, "event_a")), str(_req(args, "event_b"))
            ).model_dump(mode="json")
        if name == "save_version":
            return s.save_version(_opt_str(args.get("name"))).model_dump(mode="json")
        if name == "branch_scenario":
            return s.branch_version(
                int(_req(args, "version_id")), _opt_str(args.get("name"))
            ).model_dump(mode="json")
        if name == "add_scenario_change":
            change = ScenarioChangeWrite(
                kind=str(_req(args, "kind")),
                target=str(_req(args, "target")),
                day=int(_req(args, "day")),
                start=str(_req(args, "start")),
                end=str(_req(args, "end")),
            )
            return s.add_scenario_change(int(_req(args, "version_id")), change).model_dump(
                mode="json"
            )
        # resolve_scenario
        iterations = int(args.get("iterations") or 6000)
        return s.resolve_scenario(int(_req(args, "version_id")), iterations).model_dump(mode="json")
