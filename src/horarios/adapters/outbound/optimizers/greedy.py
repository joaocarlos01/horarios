"""Gerador construtivo *greedy* (fase construtiva do motor híbrido — Iteração 1).

Coloca os eventos um a um, na ordem do mais restrito para o menos restrito, escolhendo a
primeira posição (dia, hora, sala) que **não introduz qualquer violação hard** (H1–H5). É
determinístico (reprodutível) e mantém índices de ocupação para verificação incremental
eficiente, em vez de reavaliar o horário inteiro a cada tentativa.

Não otimiza restrições *soft* — isso é a fase de melhoria (Iteração 2). Eventos sem posição
viável ficam por colocar e são reportados.

Implementa o port ``TimetableGenerator``.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import time

from horarios.application.ports.outbound.timetable_generator import GenerationResult
from horarios.domain.model import Assignment, Day, Event, Problem, Room, TimeSlot, Timetable
from horarios.domain.services.slot_grid import DEFAULT_DAYS, add_minutes, build_start_grid


def _overlaps_any(slot: TimeSlot, occupied: list[TimeSlot]) -> bool:
    return any(slot.overlaps(other) for other in occupied)


class GreedyConstructiveGenerator:
    """Fase construtiva: preenche um horário viável, evento a evento."""

    def __init__(
        self,
        *,
        days: tuple[Day, ...] = DEFAULT_DAYS,
        first_start: time = time(8, 0),
        last_start: time = time(22, 0),
        step_minutes: int = 30,
        day_end: time = time(23, 0),
        enforce_capacity: bool = True,
    ) -> None:
        self._starts = build_start_grid(days, first_start, last_start, step_minutes)
        self._day_end = day_end
        # enforce_capacity=False (benchmark CB-CTT): capacidade é soft, aceita a maior sala livre.
        self._enforce_capacity = enforce_capacity

    def generate(self, problem: Problem) -> GenerationResult:
        virtual_room = next((r for r in problem.rooms if r.is_virtual), None)
        room_busy: dict[str, list[TimeSlot]] = defaultdict(list)
        instructor_busy: dict[str, list[TimeSlot]] = defaultdict(list)
        group_busy: dict[str, list[TimeSlot]] = defaultdict(list)

        assignments: list[Assignment] = []
        unplaced: list[str] = []

        for event in self._ordered_events(problem):
            placement = self._place(
                event, problem, virtual_room, room_busy, instructor_busy, group_busy
            )
            if placement is None:
                unplaced.append(event.id)
                continue
            slot, room = placement
            assignments.append(Assignment(event_id=event.id, slot=slot, room_id=room.id))
            if not room.is_virtual:
                room_busy[room.id].append(slot)
            instructor_id = problem.event_instructor_id(event.id)
            if instructor_id is not None:
                instructor_busy[instructor_id].append(slot)
            for gid in problem.event_group_ids(event.id):
                group_busy[gid].append(slot)

        return GenerationResult(
            timetable=Timetable(assignments=tuple(assignments)),
            unplaced=tuple(unplaced),
        )

    def _ordered_events(self, problem: Problem) -> list[Event]:
        """Ordena os eventos do mais restrito para o menos (heurística de dificuldade)."""

        def difficulty(event: Event) -> tuple[int, int, int]:
            return (
                problem.required_capacity(event.id),
                problem.event_duration(event.id),
                len(problem.event_required_features(event.id)),
            )

        return sorted(problem.events, key=difficulty, reverse=True)

    def _place(
        self,
        event: Event,
        problem: Problem,
        virtual_room: Room | None,
        room_busy: dict[str, list[TimeSlot]],
        instructor_busy: dict[str, list[TimeSlot]],
        group_busy: dict[str, list[TimeSlot]],
    ) -> tuple[TimeSlot, Room] | None:
        course = problem.course_of_event(event.id)
        instructor_id = problem.event_instructor_id(event.id)
        instructor = problem.instructor(instructor_id) if instructor_id is not None else None
        group_ids = problem.event_group_ids(event.id)
        needed = problem.required_capacity(event.id)
        duration = problem.event_duration(event.id)
        block_online = problem.event_online(event.id)
        features = problem.event_required_features(event.id)
        shift_window = problem.shift_window(course.shift) if course.shift else None

        for day, start in self._starts:
            if day == Day.SATURDAY and not course.saturday:
                continue  # H9 — curso sem aulas ao sábado
            end = add_minutes(start, duration)
            if end is None or end > self._day_end:
                continue
            slot = TimeSlot(day=day, start=start, end=end)

            if shift_window is not None and not shift_window.contains(slot):
                continue  # H6
            if instructor_id is not None and _overlaps_any(slot, instructor_busy[instructor_id]):
                continue  # H1
            if instructor is not None and any(
                slot.overlaps(blocked) for blocked in instructor.unavailability
            ):
                continue  # H5
            if any(_overlaps_any(slot, group_busy[gid]) for gid in group_ids):
                continue  # H2
            if any(slot.overlaps(blocked) for blocked in course.unavailability):
                continue  # indisponibilidade por curso (CB-CTT)

            # Sessões online (por bloco ou por dia-online do programa) usam a sala virtual.
            online = block_online or problem.programme_online(course.programme, day)
            if online and virtual_room is not None:
                return slot, virtual_room

            room = self._find_room(problem, slot, needed, features, room_busy)
            if room is not None:
                return slot, room
        return None

    def _find_room(
        self,
        problem: Problem,
        slot: TimeSlot,
        needed: int,
        required_features: frozenset[str],
        room_busy: dict[str, list[TimeSlot]],
    ) -> Room | None:
        """Melhor sala (best-fit) livre no slot que satisfaz features (H3) e capacidade (H4).

        Com ``enforce_capacity=False`` (benchmark CB-CTT) a capacidade não bloqueia: se nenhuma
        sala comporta os alunos, devolve a maior sala livre (minimiza a penalização de capacidade).
        """
        fitting: Room | None = None  # menor sala com capacidade suficiente (best-fit)
        fallback: Room | None = None  # maior sala livre (se nenhuma comporta)
        for room in problem.rooms:
            if room.is_virtual:
                continue
            if not required_features <= room.features:
                continue
            if _overlaps_any(slot, room_busy[room.id]):
                continue
            if any(slot.overlaps(blocked) for blocked in room.unavailability):
                continue  # H8 — sala indisponível (cenário)
            if room.capacity >= needed and (fitting is None or room.capacity < fitting.capacity):
                fitting = room
            if fallback is None or room.capacity > fallback.capacity:
                fallback = room
        if fitting is not None:
            return fitting
        return fallback if not self._enforce_capacity else None
