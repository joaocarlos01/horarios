"""Fase de melhoria por *Simulated Annealing* (Iteração 2).

Parte do horário construtivo e aplica movimentos de vizinhança (realocar um evento para outro
slot/sala, ou colocar um evento em falta). Aceita sempre melhorias e, com probabilidade
decrescente com a "temperatura", também pioras — o que permite escapar a ótimos locais.

A função objetivo minimizada é ``soft_penalty`` mais uma penalização por evento não colocado.
As restrições *hard* (H1–H5) são tratadas como invioláveis: um movimento só é considerado se
mantiver o horário viável (verificação incremental por índices de ocupação). As *features* de
sala são *soft* (S4), pelo que aqui não bloqueiam a colocação — apenas penalizam.

Implementa o port ``TimetableOptimizer``.
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from collections.abc import Callable
from datetime import time

from horarios.application.ports.outbound.timetable_optimizer import OptimizationResult
from horarios.domain.model import Assignment, Day, Event, Problem, Room, TimeSlot, Timetable
from horarios.domain.services.evaluation import soft_penalty
from horarios.domain.services.slot_grid import DEFAULT_DAYS, add_minutes, build_start_grid


def _overlaps_any(slot: TimeSlot, occupied: list[TimeSlot]) -> bool:
    return any(slot.overlaps(other) for other in occupied)


class SimulatedAnnealingOptimizer:
    """Meta-heurística de arrefecimento simulado para a fase de melhoria."""

    def __init__(
        self,
        *,
        max_iterations: int = 4000,
        initial_temp: float = 5.0,
        cooling: float = 0.997,
        min_temp: float = 0.05,
        unplaced_penalty: float = 20.0,
        room_attempts: int = 12,
        seed: int = 42,
        days: tuple[Day, ...] = DEFAULT_DAYS,
        first_start: time = time(8, 0),
        last_start: time = time(22, 0),
        step_minutes: int = 30,
        day_end: time = time(23, 0),
        enforce_capacity: bool = True,
        soft_fn: Callable[[Timetable, Problem], float] | None = None,
    ) -> None:
        self._max_iterations = max_iterations
        self._initial_temp = initial_temp
        self._cooling = cooling
        self._min_temp = min_temp
        self._unplaced_penalty = unplaced_penalty
        self._room_attempts = room_attempts
        self._seed = seed
        self._starts = build_start_grid(days, first_start, last_start, step_minutes)
        self._day_end = day_end
        # Benchmark CB-CTT: capacidade soft + função de custo injetada (em vez de soft_penalty).
        self._enforce_capacity = enforce_capacity
        self._soft_fn = soft_fn

    def optimize(
        self,
        problem: Problem,
        timetable: Timetable,
        *,
        trace: list[tuple[int, float, float, float, int, int]] | None = None,
        trace_every: int = 100,
    ) -> OptimizationResult:
        # ``trace`` (opcional) regista (iteração, temperatura, objetivo atual, melhor objetivo,
        # eventos colocados agora, eventos colocados no melhor) a cada ``trace_every`` iterações,
        # para a análise de convergência. Sem custo quando ``trace is None``.
        rng = random.Random(self._seed)
        virtual_room = next((r for r in problem.rooms if r.is_virtual), None)
        events = problem.events
        n_events = len(events)

        placed: dict[str, Assignment] = {a.event_id: a for a in timetable.assignments}
        room_busy: dict[str, list[TimeSlot]] = defaultdict(list)
        instructor_busy: dict[str, list[TimeSlot]] = defaultdict(list)
        group_busy: dict[str, list[TimeSlot]] = defaultdict(list)
        for assignment in placed.values():
            self._occupy(assignment, problem, room_busy, instructor_busy, group_busy, add=True)

        soft_of = self._soft_fn or soft_penalty

        def objective() -> float:
            soft = soft_of(Timetable(assignments=tuple(placed.values())), problem)
            return soft + self._unplaced_penalty * (n_events - len(placed))

        current = objective()
        initial_soft = soft_of(Timetable(assignments=tuple(placed.values())), problem)
        initial_unplaced = n_events - len(placed)

        best_placed = dict(placed)
        best_obj = current
        temp = self._initial_temp

        if trace is not None:
            trace.append((0, temp, current, best_obj, len(placed), len(best_placed)))

        for it in range(self._max_iterations):
            if trace is not None and it > 0 and it % trace_every == 0:
                trace.append((it, temp, current, best_obj, len(placed), len(best_placed)))
            event = events[rng.randrange(n_events)]
            previous = placed.pop(event.id, None)
            if previous is not None:
                self._occupy(previous, problem, room_busy, instructor_busy, group_busy, add=False)

            candidate = self._candidate(
                event, problem, virtual_room, rng, room_busy, instructor_busy, group_busy
            )
            if candidate is None:
                # Não há colocação viável; mantém o estado anterior.
                if previous is not None:
                    placed[event.id] = previous
                    self._occupy(
                        previous, problem, room_busy, instructor_busy, group_busy, add=True
                    )
                temp = max(self._min_temp, temp * self._cooling)
                continue

            placed[event.id] = candidate
            self._occupy(candidate, problem, room_busy, instructor_busy, group_busy, add=True)
            new_obj = objective()

            if self._accept(new_obj - current, temp, rng):
                current = new_obj
                if new_obj < best_obj:
                    best_obj = new_obj
                    best_placed = dict(placed)
            else:
                # Reverte para o estado anterior ao movimento.
                self._occupy(candidate, problem, room_busy, instructor_busy, group_busy, add=False)
                del placed[event.id]
                if previous is not None:
                    placed[event.id] = previous
                    self._occupy(
                        previous, problem, room_busy, instructor_busy, group_busy, add=True
                    )

            temp = max(self._min_temp, temp * self._cooling)

        if trace is not None:
            trace.append(
                (self._max_iterations, temp, current, best_obj, len(placed), len(best_placed))
            )

        best_timetable = Timetable(assignments=tuple(best_placed.values()))
        unplaced = tuple(sorted(e.id for e in events if e.id not in best_placed))
        return OptimizationResult(
            timetable=best_timetable,
            soft_penalty=soft_of(best_timetable, problem),
            unplaced=unplaced,
            iterations=self._max_iterations,
            initial_soft_penalty=initial_soft,
            initial_unplaced=initial_unplaced,
        )

    def _accept(self, delta: float, temp: float, rng: random.Random) -> bool:
        if delta <= 0:
            return True
        return rng.random() < math.exp(-delta / temp)

    def _candidate(
        self,
        event: Event,
        problem: Problem,
        virtual_room: Room | None,
        rng: random.Random,
        room_busy: dict[str, list[TimeSlot]],
        instructor_busy: dict[str, list[TimeSlot]],
        group_busy: dict[str, list[TimeSlot]],
    ) -> Assignment | None:
        event_id = event.id
        course = problem.course_of_event(event_id)
        instructor_id = problem.event_instructor_id(event_id)
        instructor = problem.instructor(instructor_id) if instructor_id is not None else None
        group_ids = problem.event_group_ids(event_id)
        needed = problem.required_capacity(event_id)
        duration = problem.event_duration(event_id)
        block_online = problem.event_online(event_id)
        shift_window = problem.shift_window(course.shift) if course.shift else None

        for _ in range(self._room_attempts):
            day, start = self._starts[rng.randrange(len(self._starts))]
            end = add_minutes(start, duration)
            if end is None or end > self._day_end:
                continue
            if day == Day.SATURDAY and not course.saturday:
                continue  # H9 — curso sem aulas ao sábado
            slot = TimeSlot(day=day, start=start, end=end)

            if shift_window is not None and not shift_window.contains(slot):
                continue
            if instructor_id is not None and _overlaps_any(slot, instructor_busy[instructor_id]):
                continue
            if instructor is not None and any(
                slot.overlaps(blocked) for blocked in instructor.unavailability
            ):
                continue
            if any(_overlaps_any(slot, group_busy[gid]) for gid in group_ids):
                continue
            if any(slot.overlaps(b) for b in course.unavailability):
                continue  # indisponibilidade por curso (CB-CTT)

            online = block_online or problem.programme_online(course.programme, day)
            if online and virtual_room is not None:
                return Assignment(event_id=event_id, slot=slot, room_id=virtual_room.id)

            feasible = [
                room
                for room in problem.rooms
                if not room.is_virtual
                and (room.capacity >= needed or not self._enforce_capacity)
                and not _overlaps_any(slot, room_busy[room.id])
                and not any(slot.overlaps(b) for b in room.unavailability)  # H8
            ]
            if feasible:
                room = feasible[rng.randrange(len(feasible))]
                return Assignment(event_id=event_id, slot=slot, room_id=room.id)
        return None

    def _occupy(
        self,
        assignment: Assignment,
        problem: Problem,
        room_busy: dict[str, list[TimeSlot]],
        instructor_busy: dict[str, list[TimeSlot]],
        group_busy: dict[str, list[TimeSlot]],
        *,
        add: bool,
    ) -> None:
        instructor_id = problem.event_instructor_id(assignment.event_id)
        group_ids = problem.event_group_ids(assignment.event_id)
        room = problem.room(assignment.room_id)
        if add:
            if not room.is_virtual:
                room_busy[assignment.room_id].append(assignment.slot)
            if instructor_id is not None:
                instructor_busy[instructor_id].append(assignment.slot)
            for gid in group_ids:
                group_busy[gid].append(assignment.slot)
        else:
            if not room.is_virtual:
                room_busy[assignment.room_id].remove(assignment.slot)
            if instructor_id is not None:
                instructor_busy[instructor_id].remove(assignment.slot)
            for gid in group_ids:
                group_busy[gid].remove(assignment.slot)
