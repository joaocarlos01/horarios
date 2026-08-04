"""Codec de instância/solução para os engines de horários por LLM.

Serializa um ``Problem`` num JSON compacto (recursos, eventos denormalizados e a grelha de
slots candidatos) para alimentar o LLM, e faz o *parsing* da solução devolvida — um JSON de
colocações — num ``GenerationResult``.

O parsing é deliberadamente **permissivo**: aceita o horário tal como o LLM o produziu (desde
que os ids e o tempo sejam válidos), sem impor as restrições hard. É esse o objetivo do estudo
comparativo — deixar que as eventuais violações apareçam depois na avaliação
(``hard_violations``), em vez de as mascarar aqui.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import time
from typing import Any

from horarios.application.ports.outbound.timetable_generator import GenerationResult
from horarios.domain.model import Assignment, Day, Problem, TimeSlot, Timetable
from horarios.domain.services.slot_grid import DEFAULT_DAYS, add_minutes


@dataclass(frozen=True)
class GridSpec:
    """Parâmetros da grelha de slots candidatos (iguais aos do greedy/SA)."""

    days: tuple[Day, ...] = DEFAULT_DAYS
    first_start: time = time(8, 0)
    last_start: time = time(22, 0)
    step_minutes: int = 30
    day_end: time = time(23, 0)


def _hhmm(t: time) -> str:
    return f"{t:%H:%M}"


def _slot_key(slot: TimeSlot) -> tuple[int, int, int]:
    return (int(slot.day), slot.start.hour, slot.start.minute)


def _slot_dict(slot: TimeSlot) -> dict[str, Any]:
    return {"day": int(slot.day), "start": _hhmm(slot.start), "end": _hhmm(slot.end)}


def serialize_problem(problem: Problem, grid: GridSpec) -> dict[str, Any]:
    """Representação JSON-able da instância, com eventos denormalizados."""
    rooms = [
        {
            "id": r.id,
            "name": r.name,
            "capacity": r.capacity,
            "features": sorted(r.features),
            "is_virtual": r.is_virtual,
        }
        for r in problem.rooms
    ]
    instructors = [
        {
            "id": i.id,
            "name": i.name,
            "unavailable": [_slot_dict(s) for s in sorted(i.unavailability, key=_slot_key)],
        }
        for i in problem.instructors
    ]
    groups = [{"id": g.id, "name": g.name, "size": g.size} for g in problem.groups]
    events = []
    for e in problem.events:
        course = problem.course_of_event(e.id)
        events.append(
            {
                "event_id": e.id,
                "course": course.name,
                "instructor_id": course.instructor_id,
                "group_ids": list(course.group_ids),
                "size": problem.required_capacity(e.id),
                "session_minutes": course.session_minutes,
                "online": course.online,
                "required_features": sorted(course.required_features),
            }
        )
    virtual = next((r.id for r in problem.rooms if r.is_virtual), None)
    return {
        "grid": {
            "days": [int(d) for d in grid.days],
            "first_start": _hhmm(grid.first_start),
            "last_start": _hhmm(grid.last_start),
            "step_minutes": grid.step_minutes,
            "day_end": _hhmm(grid.day_end),
        },
        "virtual_room_id": virtual,
        "rooms": rooms,
        "instructors": instructors,
        "groups": groups,
        "events": events,
    }


def problem_to_json(problem: Problem, grid: GridSpec) -> str:
    """A instância serializada em JSON (para embeber no prompt ou passar ao solver)."""
    return json.dumps(serialize_problem(problem, grid), ensure_ascii=False, indent=2)


def _load_json(text: str) -> Any | None:
    """Carrega o primeiro objeto JSON do texto, tolerando prosa à volta e truncagem no fim.

    LLMs pequenos por vezes omitem o ``}`` final ou cortam a resposta a meio. Fazemos uma
    varredura *string-aware*: se encontrarmos um objeto balanceado, usamo-lo; caso contrário,
    tentamos reparar fechando as strings e os brackets que ficaram por fechar.
    """
    start = text.find("{")
    if start == -1:
        return None
    candidate = text[start:]
    stack: list[str] = []
    in_string = False
    escape = False
    balanced_end: int | None = None
    for i, ch in enumerate(candidate):
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch in "{[":
            stack.append(ch)
        elif ch in "}]":
            if stack:
                stack.pop()
            if not stack:
                balanced_end = i + 1
                break
    if balanced_end is not None:
        try:
            return json.loads(candidate[:balanced_end])
        except json.JSONDecodeError:
            pass
    repaired = candidate + ('"' if in_string else "")
    repaired = repaired.rstrip().rstrip(",")
    for ch in reversed(stack):
        repaired += "}" if ch == "{" else "]"
    try:
        return json.loads(repaired)
    except json.JSONDecodeError:
        return None


def _parse_time(value: Any) -> time | None:
    if not isinstance(value, str):
        return None
    try:
        return time.fromisoformat(value)
    except ValueError:
        return None


def _parse_day(value: Any) -> Day | None:
    try:
        return Day(int(value))
    except (ValueError, TypeError):
        return None


def parse_solution(problem: Problem, raw: str, grid: GridSpec) -> GenerationResult:
    """Faz o parsing permissivo da solução do LLM num ``GenerationResult``.

    A duração de cada evento é recalculada a partir da disciplina (``session_minutes``), pelo
    que o LLM só decide o *dia*, a *hora de início* e a *sala*. Colocações com ids inexistentes,
    tempo inválido ou eventos repetidos são descartadas; o evento fica por colocar.
    """
    empty = GenerationResult(Timetable(), tuple(e.id for e in problem.events))
    data = _load_json(raw)
    if data is None:
        return empty
    items = data.get("assignments") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return empty

    valid_events = {e.id for e in problem.events}
    valid_rooms = {r.id for r in problem.rooms}
    assignments: list[Assignment] = []
    placed: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        event_id = item.get("event_id")
        room_id = item.get("room_id")
        if event_id not in valid_events or event_id in placed:
            continue
        if room_id not in valid_rooms:
            continue
        start = _parse_time(item.get("start"))
        if start is None:
            continue
        day = _parse_day(item.get("day"))
        if day is None:
            continue
        end = add_minutes(start, problem.course_of_event(event_id).session_minutes)
        if end is None:
            continue
        try:
            slot = TimeSlot(day=day, start=start, end=end)
        except ValueError:
            continue
        assignments.append(Assignment(event_id=event_id, slot=slot, room_id=room_id))
        placed.add(event_id)

    unplaced = tuple(e.id for e in problem.events if e.id not in placed)
    return GenerationResult(Timetable(assignments=tuple(assignments)), unplaced)
