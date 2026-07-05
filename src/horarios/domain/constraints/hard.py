"""Restrições *hard* (H1–H5): a sua violação torna o horário inviável.

Catálogo derivado da formulação geral do UCTP (Schaerf 1999; Burke & Petrovic 2002)
e adaptado à realidade da ESGTS. Ver ``docs/requirements.md`` secção 4.
"""

from __future__ import annotations

from itertools import combinations

from horarios.domain.constraints.base import Constraint, Severity, Violation
from horarios.domain.model import Assignment, Problem, Timetable


def _clashing_pairs(timetable: Timetable) -> list[tuple[Assignment, Assignment]]:
    """Pares de colocações cujos slots se sobrepõem no tempo."""
    return [(a, b) for a, b in combinations(timetable.assignments, 2) if a.slot.overlaps(b.slot)]


class NoInstructorClash(Constraint):
    """H1 — Um docente não pode lecionar dois eventos sobrepostos no tempo."""

    id = "H1"
    severity = Severity.HARD

    def evaluate(self, timetable: Timetable, problem: Problem) -> list[Violation]:
        violations: list[Violation] = []
        for a, b in _clashing_pairs(timetable):
            ia = problem.course_of_event(a.event_id).instructor_id
            ib = problem.course_of_event(b.event_id).instructor_id
            if ia == ib:
                violations.append(
                    Violation(
                        constraint_id=self.id,
                        severity=self.severity,
                        message=(
                            f"Docente {problem.instructor(ia).name} com dois eventos "
                            f"sobrepostos ({a.slot}, {b.slot})."
                        ),
                        penalty=1.0,
                        involved=(a.event_id, b.event_id, ia),
                    )
                )
        return violations


class NoGroupClash(Constraint):
    """H2 — Uma turma não pode ter dois eventos sobrepostos no tempo."""

    id = "H2"
    severity = Severity.HARD

    def evaluate(self, timetable: Timetable, problem: Problem) -> list[Violation]:
        violations: list[Violation] = []
        for a, b in _clashing_pairs(timetable):
            groups_a = set(problem.course_of_event(a.event_id).group_ids)
            groups_b = set(problem.course_of_event(b.event_id).group_ids)
            shared = groups_a & groups_b
            for gid in sorted(shared):
                violations.append(
                    Violation(
                        constraint_id=self.id,
                        severity=self.severity,
                        message=(
                            f"Turma {problem.group(gid).name} com dois eventos "
                            f"sobrepostos ({a.slot}, {b.slot})."
                        ),
                        penalty=1.0,
                        involved=(a.event_id, b.event_id, gid),
                    )
                )
        return violations


class NoRoomClash(Constraint):
    """H3 — Uma sala não pode acolher dois eventos sobrepostos no tempo."""

    id = "H3"
    severity = Severity.HARD

    def evaluate(self, timetable: Timetable, problem: Problem) -> list[Violation]:
        violations: list[Violation] = []
        for a, b in _clashing_pairs(timetable):
            if a.room_id != b.room_id:
                continue
            if problem.room(a.room_id).is_virtual:
                continue
            violations.append(
                Violation(
                    constraint_id=self.id,
                    severity=self.severity,
                    message=(
                        f"Sala {problem.room(a.room_id).name} com dois eventos "
                        f"sobrepostos ({a.slot}, {b.slot})."
                    ),
                    penalty=1.0,
                    involved=(a.event_id, b.event_id, a.room_id),
                )
            )
        return violations


class RoomCapacity(Constraint):
    """H4 — A capacidade da sala deve comportar os alunos do evento."""

    id = "H4"
    severity = Severity.HARD

    def evaluate(self, timetable: Timetable, problem: Problem) -> list[Violation]:
        violations: list[Violation] = []
        for a in timetable.assignments:
            room = problem.room(a.room_id)
            if room.is_virtual:
                continue
            needed = problem.required_capacity(a.event_id)
            if room.capacity < needed:
                violations.append(
                    Violation(
                        constraint_id=self.id,
                        severity=self.severity,
                        message=(
                            f"Sala {room.name} (cap. {room.capacity}) insuficiente para "
                            f"{needed} alunos."
                        ),
                        penalty=1.0,
                        involved=(a.event_id, a.room_id),
                    )
                )
        return violations


class InstructorUnavailable(Constraint):
    """H5 — Um evento não pode cair num slot de indisponibilidade do docente."""

    id = "H5"
    severity = Severity.HARD

    def evaluate(self, timetable: Timetable, problem: Problem) -> list[Violation]:
        violations: list[Violation] = []
        for a in timetable.assignments:
            instructor_id = problem.course_of_event(a.event_id).instructor_id
            instructor = problem.instructor(instructor_id)
            if any(a.slot.overlaps(blocked) for blocked in instructor.unavailability):
                violations.append(
                    Violation(
                        constraint_id=self.id,
                        severity=self.severity,
                        message=(f"Docente {instructor.name} indisponível no slot {a.slot}."),
                        penalty=1.0,
                        involved=(a.event_id, instructor_id),
                    )
                )
        return violations


ALL_HARD: tuple[Constraint, ...] = (
    NoInstructorClash(),
    NoGroupClash(),
    NoRoomClash(),
    RoomCapacity(),
    InstructorUnavailable(),
)
"""Catálogo de restrições hard, na ordem de avaliação."""
