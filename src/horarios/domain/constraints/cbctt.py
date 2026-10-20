"""Função-objetivo e viabilidade do benchmark CB-CTT (ITC-2007 Track 3, variante UD2).

Isolado do catálogo ESGTS (``ALL_HARD``/``ALL_SOFT``): só é usado nas corridas de benchmark.
O custo soft do CB-CTT é a soma pesada de quatro componentes (Di Gaspero, McCollum & Schaerf, 2007):

- **RoomCapacity** (peso 1): alunos a mais relativamente à capacidade da sala, por aula;
- **MinimumWorkingDays** (peso 5): dias letivos em falta face ao mínimo de cada curso;
- **IsolatedLectures** (peso 2): aulas sem outra adjacente (no período anterior/seguinte) no mesmo currículo;
- **RoomStability** (peso 1): salas distintas além da primeira usadas por cada curso.

As restrições *hard* são: sem choque de docente (H1), sem choque de currículo (H2), uma aula por
sala/período (H3) e respeito pela indisponibilidade do curso.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from horarios.domain.constraints.hard import NoGroupClash, NoInstructorClash, NoRoomClash
from horarios.domain.model import Problem, Timetable

CBCTT_FIRST_HOUR = 8  # período p -> hora 08:00 + p (tem de coincidir com o importador)

W_CAPACITY = 1
W_MIN_DAYS = 5
W_ISOLATED = 2
W_ROOM_STABILITY = 1


@dataclass(frozen=True)
class CbcttCost:
    """Decomposição do custo CB-CTT (já com os pesos aplicados no total)."""

    total: int
    room_capacity: int
    min_working_days: int
    isolated_lectures: int
    room_stability: int


def _period(hour: int) -> int:
    return hour - CBCTT_FIRST_HOUR


def cbctt_cost(timetable: Timetable, problem: Problem, min_days: dict[str, int]) -> CbcttCost:
    """Custo CB-CTT (UD2) de um horário, decomposto pelas quatro componentes."""
    capacity = 0
    days_by_course: dict[str, set[int]] = defaultdict(set)
    rooms_by_course: dict[str, set[str]] = defaultdict(set)
    # Currículo+dia -> períodos ocupados (no máximo uma aula por período, por H2).
    periods_by_curr_day: dict[tuple[str, int], set[int]] = defaultdict(set)

    for a in timetable.assignments:
        course = problem.course_of_event(a.event_id)
        room = problem.room(a.room_id)
        students = problem.required_capacity(a.event_id)
        if room.capacity < students:
            capacity += students - room.capacity
        day = int(a.slot.day)
        per = _period(a.slot.start.hour)
        days_by_course[course.id].add(day)
        rooms_by_course[course.id].add(a.room_id)
        for q in problem.event_group_ids(a.event_id):
            periods_by_curr_day[(q, day)].add(per)

    min_working_days = 0
    for cid, needed in min_days.items():
        used = len(days_by_course.get(cid, ()))
        if used < needed:
            min_working_days += needed - used

    room_stability = sum(max(0, len(rooms) - 1) for rooms in rooms_by_course.values())

    isolated = 0
    for periods in periods_by_curr_day.values():
        for p in periods:
            if (p - 1) not in periods and (p + 1) not in periods:
                isolated += 1

    total = (
        W_CAPACITY * capacity
        + W_MIN_DAYS * min_working_days
        + W_ISOLATED * isolated
        + W_ROOM_STABILITY * room_stability
    )
    return CbcttCost(total, capacity, min_working_days, isolated, room_stability)


def cbctt_hard_violations(timetable: Timetable, problem: Problem) -> int:
    """Nº de violações *hard* do CB-CTT: H1, H2, H3 e indisponibilidade de curso.

    A capacidade de sala NÃO é hard no CB-CTT (é penalizada pelo custo soft).
    """
    n = (
        len(NoInstructorClash().evaluate(timetable, problem))
        + len(NoGroupClash().evaluate(timetable, problem))
        + len(NoRoomClash().evaluate(timetable, problem))
    )
    for a in timetable.assignments:
        course = problem.course_of_event(a.event_id)
        if any(a.slot.overlaps(b) for b in course.unavailability):
            n += 1
    return n
