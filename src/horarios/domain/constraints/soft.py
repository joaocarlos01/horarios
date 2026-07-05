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
        course = problem.course_of_event(assignment.event_id)
        span = _span_minutes(assignment.slot)
        for gid in course.group_ids:
            spans[(gid, int(assignment.slot.day))].append(span)
    return spans


class InstructorPreference(Constraint):
    """S1 — Penaliza lecionar fora dos slots preferidos do docente."""

    id = "S1"
    severity = Severity.SOFT
    weight = 1.0

    def evaluate(self, timetable: Timetable, problem: Problem) -> list[Violation]:
        violations: list[Violation] = []
        for assignment in timetable.assignments:
            instructor = problem.instructor(
                problem.course_of_event(assignment.event_id).instructor_id
            )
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
    """S3 — Penaliza dias sobrecarregados de uma turma (carga mal distribuída)."""

    id = "S3"
    severity = Severity.SOFT
    weight = 1.0
    max_day_minutes = 480  # 8 horas

    def evaluate(self, timetable: Timetable, problem: Problem) -> list[Violation]:
        violations: list[Violation] = []
        for (gid, day), spans in _group_day_spans(timetable, problem).items():
            total = sum(end - start for start, end in spans)
            excess = total - self.max_day_minutes
            if excess > 0:
                violations.append(
                    Violation(
                        constraint_id=self.id,
                        severity=self.severity,
                        message=f"Turma {problem.group(gid).name}: {total} min em {Day(day).pt_label} (excesso {excess}).",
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
            missing = course.required_features - room.features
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


ALL_SOFT: tuple[Constraint, ...] = (
    InstructorPreference(),
    MinimizeIdleGaps(),
    BalanceWorkload(),
    RoomSuitability(),
)
"""Catálogo de restrições soft, na ordem de avaliação."""
