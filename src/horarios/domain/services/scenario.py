"""Alterações de cenário ("e-se"): overrides de disponibilidade aplicados a um ``Problem``.

Um cenário torna recursos indisponíveis (uma sala ou um docente, num intervalo de um dia)
e re-resolve. Aqui construímos, sem mutação, um ``Problem`` modificado a partir do base mais
as alterações; o motor existente trata do resto — as restrições H5/H8 e o *greedy* já
respeitam as indisponibilidades de docente e de sala.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import time

from horarios.domain.model import Day, Problem, TimeSlot

ROOM_UNAVAILABLE = "room_unavailable"
INSTRUCTOR_UNAVAILABLE = "instructor_unavailable"


@dataclass(frozen=True)
class ScenarioChange:
    """Torna um recurso indisponível num intervalo de um dia."""

    kind: str  # ROOM_UNAVAILABLE | INSTRUCTOR_UNAVAILABLE
    target: str  # código da sala ou do docente
    day: Day
    start: time
    end: time


def apply_scenario_changes(problem: Problem, changes: Sequence[ScenarioChange]) -> Problem:
    """Novo ``Problem`` = base + indisponibilidades extra de salas/docentes (imutável)."""
    room_blocks: dict[str, set[TimeSlot]] = {}
    instr_blocks: dict[str, set[TimeSlot]] = {}
    for c in changes:
        slot = TimeSlot(day=c.day, start=c.start, end=c.end)
        if c.kind == ROOM_UNAVAILABLE:
            room_blocks.setdefault(c.target, set()).add(slot)
        elif c.kind == INSTRUCTOR_UNAVAILABLE:
            instr_blocks.setdefault(c.target, set()).add(slot)
        else:
            raise ValueError(f"Tipo de alteração de cenário desconhecido: {c.kind}")

    rooms = tuple(
        r.model_copy(update={"unavailability": r.unavailability | frozenset(room_blocks[r.id])})
        if r.id in room_blocks
        else r
        for r in problem.rooms
    )
    instructors = tuple(
        i.model_copy(update={"unavailability": i.unavailability | frozenset(instr_blocks[i.id])})
        if i.id in instr_blocks
        else i
        for i in problem.instructors
    )
    # Reconstruído pelo construtor (não model_copy) para reindexar os PrivateAttr do Problem.
    return Problem(
        rooms=rooms,
        instructors=instructors,
        groups=problem.groups,
        courses=problem.courses,
        events=problem.events,
        slots=problem.slots,
        shift_windows=problem.shift_windows,
        online_days=problem.online_days,
    )
