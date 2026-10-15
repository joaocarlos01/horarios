"""Restrições *soft* (S1–S4): penalizam a função objetivo sem inviabilizar o horário.

Ao contrário das *hard*, a sua violação não torna o horário inviável — acrescenta um custo
ponderado (``penalty``) que a fase de melhoria (meta-heurística) procura minimizar. Cada
restrição tem um ``weight`` configurável. Ver ``docs/requirements.md`` secção 4.
"""

from __future__ import annotations

from collections import defaultdict

from horarios.domain.constraints.base import Constraint, Severity, Violation
from horarios.domain.model import Day, Problem, TimeSlot, Timetable


def _span_minutes(slot: TimeSlot) -> tuple[int, int]:
    start = slot.start.hour * 60 + slot.start.minute
    end = slot.end.hour * 60 + slot.end.minute
    return start, end


def _group_day_spans(
    timetable: Timetable, problem: Problem
) -> dict[tuple[str, int], list[tuple[int, int]]]:
    """Intervalos (início, fim) por (turma, dia), a partir das colocações."""
    spans: dict[tuple[str, int], list[tuple[int, int]]] = defaultdict(list)
    for assignment in timetable.assignments:
        span = _span_minutes(assignment.slot)
        for gid in problem.event_group_ids(assignment.event_id):
            spans[(gid, int(assignment.slot.day))].append(span)
    return spans


def _diurno_groups(problem: Problem) -> set[str]:
    """Turmas com pelo menos uma disciplina de regime diurno (sujeitas a almoço)."""
    out: set[str] = set()
    for event in problem.events:
        if problem.course_of_event(event.id).shift == "diurno":
            out.update(problem.event_group_ids(event.id))
    return out


def _max_free_in_window(spans: list[tuple[int, int]], win_start: int, win_end: int) -> int:
    """Maior bloco de minutos contíguos livres dentro de [win_start, win_end]."""
    busy = sorted(
        (max(s, win_start), min(e, win_end)) for s, e in spans if e > win_start and s < win_end
    )
    cursor = win_start
    best = 0
    for s, e in busy:
        if s > cursor:
            best = max(best, s - cursor)
        cursor = max(cursor, e)
    return max(best, win_end - cursor)


class InstructorPreference(Constraint):
    """S1 — Penaliza lecionar fora dos slots preferidos do docente."""

    id = "S1"
    severity = Severity.SOFT
    weight = 1.0

    def evaluate(self, timetable: Timetable, problem: Problem) -> list[Violation]:
        violations: list[Violation] = []
        for assignment in timetable.assignments:
            instructor_id = problem.event_instructor_id(assignment.event_id)
            if instructor_id is None:
                continue  # evento sem docente ("a contratar" / inativo) — sem preferências
            instructor = problem.instructor(instructor_id)
            if not instructor.preferences:
                continue
            if not any(assignment.slot.overlaps(pref) for pref in instructor.preferences):
                violations.append(
                    Violation(
                        constraint_id=self.id,
                        severity=self.severity,
                        message=f"Docente {instructor.name} fora da preferência em {assignment.slot}.",
                        penalty=self.weight,
                        involved=(assignment.event_id, instructor.id),
                    )
                )
        return violations


class MinimizeIdleGaps(Constraint):
    """S2 — Penaliza janelas (tempo livre entre aulas) no horário de cada turma."""

    id = "S2"
    severity = Severity.SOFT
    weight = 1.0

    def evaluate(self, timetable: Timetable, problem: Problem) -> list[Violation]:
        violations: list[Violation] = []
        for (gid, day), spans in _group_day_spans(timetable, problem).items():
            ordered = sorted(spans)
            gap = sum(
                max(0, nxt[0] - cur[1]) for cur, nxt in zip(ordered, ordered[1:], strict=False)
            )
            if gap > 0:
                violations.append(
                    Violation(
                        constraint_id=self.id,
                        severity=self.severity,
                        message=f"Turma {problem.group(gid).name}: {gap} min de janelas em {Day(day).pt_label}.",
                        penalty=self.weight * gap / 60,
                        involved=(gid,),
                    )
                )
        return violations


class BalanceWorkload(Constraint):
    """S3 — Penaliza dias que excedem o limite de horas/dia configurado para o curso da turma.

    O limite é por curso (``Problem.daily_limit_of_group``); cursos sem limite não são penalizados.
    """

    id = "S3"
    severity = Severity.SOFT
    weight = 1.0

    def evaluate(self, timetable: Timetable, problem: Problem) -> list[Violation]:
        violations: list[Violation] = []
        for (gid, day), spans in _group_day_spans(timetable, problem).items():
            limit = problem.daily_limit_of_group(gid)
            if limit is None:
                continue  # curso sem limite diário configurado
            total = sum(end - start for start, end in spans)
            excess = total - limit
            if excess > 0:
                violations.append(
                    Violation(
                        constraint_id=self.id,
                        severity=self.severity,
                        message=(
                            f"Turma {problem.group(gid).name}: {total} min em "
                            f"{Day(day).pt_label} (limite {limit}, excesso {excess})."
                        ),
                        penalty=self.weight * excess / 60,
                        involved=(gid,),
                    )
                )
        return violations


class RoomSuitability(Constraint):
    """S4 — Penaliza salas sem as features pedagógicas requeridas pela disciplina."""

    id = "S4"
    severity = Severity.SOFT
    weight = 1.0

    def evaluate(self, timetable: Timetable, problem: Problem) -> list[Violation]:
        violations: list[Violation] = []
        for assignment in timetable.assignments:
            room = problem.room(assignment.room_id)
            if room.is_virtual:
                continue
            course = problem.course_of_event(assignment.event_id)
            missing = problem.event_required_features(assignment.event_id) - room.features
            if missing:
                violations.append(
                    Violation(
                        constraint_id=self.id,
                        severity=self.severity,
                        message=f"Sala {room.name} sem features {sorted(missing)} para {course.name}.",
                        penalty=self.weight * len(missing),
                        involved=(assignment.event_id, room.id),
                    )
                )
        return violations


class LunchBreak(Constraint):
    """S5 — Penaliza turmas diurnas sem 1h contígua livre ao almoço (12:00–13:30)."""

    id = "S5"
    severity = Severity.SOFT
    weight = 1.0
    window_start = 12 * 60  # 12:00
    window_end = 13 * 60 + 30  # 13:30
    needed = 60  # minutos contíguos livres

    def evaluate(self, timetable: Timetable, problem: Problem) -> list[Violation]:
        diurno = _diurno_groups(problem)
        violations: list[Violation] = []
        for (gid, day), spans in _group_day_spans(timetable, problem).items():
            if gid not in diurno:
                continue
            free = _max_free_in_window(spans, self.window_start, self.window_end)
            if free < self.needed:
                shortfall = self.needed - free
                violations.append(
                    Violation(
                        constraint_id=self.id,
                        severity=self.severity,
                        message=(
                            f"Turma {problem.group(gid).name}: sem 1h livre ao almoço em "
                            f"{Day(day).pt_label} (só {free} min livres)."
                        ),
                        penalty=self.weight * shortfall / 60,
                        involved=(gid,),
                    )
                )
        return violations


ALL_SOFT: tuple[Constraint, ...] = (
    InstructorPreference(),
    MinimizeIdleGaps(),
    BalanceWorkload(),
    RoomSuitability(),
    LunchBreak(),
)
"""Catálogo de restrições soft, na ordem de avaliação."""
