"""Restrições *hard* (H1–H9): a sua violação torna o horário inviável.

Catálogo derivado da formulação geral do UCTP (Schaerf 1999; Burke & Petrovic 2002)
e adaptado à realidade da ESGTS. Ver ``docs/requirements.md`` secção 4.
"""

from __future__ import annotations

from itertools import combinations

from horarios.domain.constraints.base import Constraint, Severity, Violation
from horarios.domain.model import Assignment, Day, Problem, Timetable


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
            ia = problem.event_instructor_id(a.event_id)
            ib = problem.event_instructor_id(b.event_id)
            if ia is not None and ia == ib:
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
            groups_a = set(problem.event_group_ids(a.event_id))
            groups_b = set(problem.event_group_ids(b.event_id))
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
            instructor_id = problem.event_instructor_id(a.event_id)
            if instructor_id is None:
                continue  # evento sem docente ("a contratar" / inativo) — H5 não se aplica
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


class WithinShiftWindow(Constraint):
    """H6 — Um evento deve caber na janela horária do regime do seu curso (diurno/pós-laboral)."""

    id = "H6"
    severity = Severity.HARD

    def evaluate(self, timetable: Timetable, problem: Problem) -> list[Violation]:
        violations: list[Violation] = []
        for a in timetable.assignments:
            course = problem.course_of_event(a.event_id)
            if course.shift is None:
                continue
            window = problem.shift_window(course.shift)
            if window is None or window.contains(a.slot):
                continue
            violations.append(
                Violation(
                    constraint_id=self.id,
                    severity=self.severity,
                    message=(
                        f"{course.name} ({course.shift}) fora da janela "
                        f"{window.start:%H:%M}-{window.end:%H:%M} em {a.slot}."
                    ),
                    penalty=1.0,
                    involved=(a.event_id,),
                )
            )
        return violations


class OnlineDayRespected(Constraint):
    """H7 — Uma aula de um programa no seu dia-online tem de estar online (sala virtual)."""

    id = "H7"
    severity = Severity.HARD

    def evaluate(self, timetable: Timetable, problem: Problem) -> list[Violation]:
        violations: list[Violation] = []
        for a in timetable.assignments:
            course = problem.course_of_event(a.event_id)
            if not problem.programme_online(course.programme, a.slot.day):
                continue
            if problem.room(a.room_id).is_virtual:
                continue
            violations.append(
                Violation(
                    constraint_id=self.id,
                    severity=self.severity,
                    message=(
                        f"{course.name} em {a.slot}: {a.slot.day.pt_label} é dia online de "
                        f"{course.programme}, mas a aula não está online."
                    ),
                    penalty=1.0,
                    involved=(a.event_id, a.room_id),
                )
            )
        return violations


class RoomUnavailable(Constraint):
    """H8 — Um evento não pode cair num slot de indisponibilidade da sala (ex.: cenário)."""

    id = "H8"
    severity = Severity.HARD

    def evaluate(self, timetable: Timetable, problem: Problem) -> list[Violation]:
        violations: list[Violation] = []
        for a in timetable.assignments:
            room = problem.room(a.room_id)
            if room.is_virtual:
                continue
            if any(a.slot.overlaps(blocked) for blocked in room.unavailability):
                violations.append(
                    Violation(
                        constraint_id=self.id,
                        severity=self.severity,
                        message=f"Sala {room.name} indisponível no slot {a.slot}.",
                        penalty=1.0,
                        involved=(a.event_id, a.room_id),
                    )
                )
        return violations


class SaturdayNotAllowed(Constraint):
    """H9 — Uma aula só pode ser ao sábado se a disciplina (curso/ano) o permitir."""

    id = "H9"
    severity = Severity.HARD

    def evaluate(self, timetable: Timetable, problem: Problem) -> list[Violation]:
        violations: list[Violation] = []
        for a in timetable.assignments:
            if a.slot.day != Day.SATURDAY:
                continue
            course = problem.course_of_event(a.event_id)
            if not course.saturday:
                violations.append(
                    Violation(
                        constraint_id=self.id,
                        severity=self.severity,
                        message=f"{course.name} ao sábado, mas o curso não tem aulas ao sábado.",
                        penalty=1.0,
                        involved=(a.event_id,),
                    )
                )
        return violations


ALL_HARD: tuple[Constraint, ...] = (
    NoInstructorClash(),
    NoGroupClash(),
    NoRoomClash(),
    RoomCapacity(),
    InstructorUnavailable(),
    WithinShiftWindow(),
    OnlineDayRespected(),
    RoomUnavailable(),
    SaturdayNotAllowed(),
)
"""Catálogo de restrições hard, na ordem de avaliação."""
