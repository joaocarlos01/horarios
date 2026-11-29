"""Camada de explicabilidade (XAI) — Iteração 3.

Traduz o estado do motor de otimização em justificações legíveis: diagnostica a qualidade de
um horário (violações hard, penalização soft desagregada por restrição) e, sobretudo, explica
**porque é que um evento não foi colocado**, identificando a restrição-bottleneck e sugerindo a
relaxação mínima (raciocínio contrafactual — RF-9). Consome o modelo de domínio e o catálogo de
restrições; a formulação em linguagem natural mais rica fica para o adapter LLM (Iteração 4).
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import time

from horarios.domain.constraints import ALL_SOFT
from horarios.domain.model import Day, Problem, TimeSlot, Timetable
from horarios.domain.services.evaluation import hard_violations, soft_violations
from horarios.domain.services.slot_grid import DEFAULT_DAYS, add_minutes, build_start_grid

_SOFT_DESC: dict[str, str] = {
    "S1": "Preferências de docentes",
    "S2": "Janelas nos horários das turmas",
    "S3": "Distribuição da carga semanal",
    "S4": "Adequação pedagógica das salas",
    "S5": "Hora de almoço das turmas",
}

_HARD_DESC: dict[str, str] = {
    "H1": "Choque de docente",
    "H2": "Choque de turma",
    "H3": "Choque de sala",
    "H4": "Capacidade de sala insuficiente",
    "H5": "Docente indisponível",
    "H6": "Fora da janela do regime",
    "H7": "Dia online não respeitado",
    "H8": "Sala indisponível",
    "H9": "Aula ao sábado não permitida",
}

_REASON_TEXT: dict[str, str] = {
    "docente_indisponivel": "docente indisponível em todos os slots livres",
    "docente_ocupado": "docente já ocupado em todos os slots livres da turma",
    "turma_ocupada": "turma já ocupada em todos os slots candidatos",
    "sem_sala": "nenhuma sala com capacidade suficiente livre",
    "colocavel": "colocável — bastaria mais tempo de otimização",
}


@dataclass(frozen=True)
class ConstraintBreakdown:
    """Contribuição de uma restrição soft para a penalização total."""

    constraint_id: str
    description: str
    count: int
    penalty: float


@dataclass(frozen=True)
class UnplacedReason:
    """Explicação de porque um evento não foi colocado, com relaxação sugerida."""

    event_id: str
    course_name: str
    reason: str
    detail: str
    suggestion: str


@dataclass(frozen=True)
class HardBreakdown:
    """Violações hard de uma restrição: contagem e exemplos de mensagens."""

    constraint_id: str
    description: str
    count: int
    samples: tuple[str, ...]


@dataclass(frozen=True)
class Diagnosis:
    """Diagnóstico global de um horário."""

    total_events: int
    placed: int
    hard_violations: int
    soft_total: float
    soft_breakdown: tuple[ConstraintBreakdown, ...]
    unplaced_reasons: tuple[UnplacedReason, ...]
    hard_breakdown: tuple[HardBreakdown, ...] = ()


def hard_breakdown(timetable: Timetable, problem: Problem) -> list[HardBreakdown]:
    """Violações hard desagregadas por restrição (H1–H9), com exemplos."""
    by_id: dict[str, list[str]] = {}
    for v in hard_violations(timetable, problem):
        by_id.setdefault(v.constraint_id, []).append(v.message)
    return [
        HardBreakdown(
            constraint_id=cid,
            description=_HARD_DESC.get(cid, cid),
            count=len(msgs),
            samples=tuple(msgs[:5]),
        )
        for cid, msgs in sorted(by_id.items())
    ]


def soft_breakdown(timetable: Timetable, problem: Problem) -> list[ConstraintBreakdown]:
    """Penalização soft desagregada por restrição (S1–S4)."""
    breakdown: list[ConstraintBreakdown] = []
    for constraint in ALL_SOFT:
        violations = constraint.evaluate(timetable, problem)
        breakdown.append(
            ConstraintBreakdown(
                constraint_id=constraint.id,
                description=_SOFT_DESC.get(constraint.id, constraint.id),
                count=len(violations),
                penalty=sum(v.penalty for v in violations),
            )
        )
    return breakdown


def _occupancy(
    timetable: Timetable, problem: Problem, exclude: frozenset[str] = frozenset()
) -> tuple[dict[str, list[TimeSlot]], dict[str, list[TimeSlot]], dict[str, list[TimeSlot]]]:
    room_busy: dict[str, list[TimeSlot]] = defaultdict(list)
    instructor_busy: dict[str, list[TimeSlot]] = defaultdict(list)
    group_busy: dict[str, list[TimeSlot]] = defaultdict(list)
    for assignment in timetable.assignments:
        if assignment.event_id in exclude:
            continue
        if not problem.room(assignment.room_id).is_virtual:
            room_busy[assignment.room_id].append(assignment.slot)
        instructor_id = problem.event_instructor_id(assignment.event_id)
        if instructor_id is not None:
            instructor_busy[instructor_id].append(assignment.slot)
        for gid in problem.event_group_ids(assignment.event_id):
            group_busy[gid].append(assignment.slot)
    return room_busy, instructor_busy, group_busy


def explain_unplaced(
    problem: Problem,
    timetable: Timetable,
    event_id: str,
    *,
    first_start: time = time(8, 0),
    last_start: time = time(22, 0),
    step_minutes: int = 30,
    day_end: time = time(23, 0),
) -> UnplacedReason:
    """Determina a restrição-bottleneck que impede a colocação de um evento."""
    room_busy, instructor_busy, group_busy = _occupancy(timetable, problem)
    starts = build_start_grid(DEFAULT_DAYS, first_start, last_start, step_minutes)

    course = problem.course_of_event(event_id)
    instructor_id = problem.event_instructor_id(event_id)
    instructor = problem.instructor(instructor_id) if instructor_id is not None else None
    needed = problem.required_capacity(event_id)
    features = problem.event_required_features(event_id)
    shift_window = problem.shift_window(course.shift) if course.shift else None
    group_ids = problem.event_group_ids(event_id)
    has_virtual = any(r.is_virtual for r in problem.rooms)

    duration = problem.event_duration(event_id)
    counts: Counter[str] = Counter()
    for day, start in starts:
        end = add_minutes(start, duration)
        if end is None or end > day_end:
            continue
        slot = TimeSlot(day=day, start=start, end=end)
        # Slots intrinsecamente inviáveis não são candidatos: fora da janela do regime (H6) ou
        # num sábado não permitido (H9). Contá-los sobrestimaria a colocabilidade do evento.
        if day == Day.SATURDAY and not course.saturday:
            continue
        if shift_window is not None and not shift_window.contains(slot):
            continue
        if instructor is not None and any(slot.overlaps(b) for b in instructor.unavailability):
            counts["docente_indisponivel"] += 1
            continue
        if instructor_id is not None and any(
            slot.overlaps(b) for b in instructor_busy[instructor_id]
        ):
            counts["docente_ocupado"] += 1
            continue
        if any(slot.overlaps(b) for gid in group_ids for b in group_busy[gid]):
            counts["turma_ocupada"] += 1
            continue
        # Dia online do programa (H7): o evento usa a sala virtual e fica colocável.
        online = problem.event_online(event_id) or problem.programme_online(course.programme, day)
        if online and has_virtual:
            counts["colocavel"] += 1
            continue
        has_room = any(
            not r.is_virtual
            and features <= r.features
            and r.capacity >= needed
            and not any(slot.overlaps(b) for b in room_busy[r.id])
            and not any(slot.overlaps(b) for b in r.unavailability)
            for r in problem.rooms
        )
        counts["colocavel" if has_room else "sem_sala"] += 1

    reason = counts.most_common(1)[0][0] if counts else "colocavel"
    return UnplacedReason(
        event_id=event_id,
        course_name=course.name,
        reason=reason,
        detail=f"{course.name} ({needed} alunos): {_REASON_TEXT[reason]}.",
        suggestion=_suggestion(reason, problem, instructor_id, needed),
    )


def _suggestion(reason: str, problem: Problem, instructor_id: str | None, needed: int) -> str:
    if reason in {"docente_ocupado", "docente_indisponivel"} and instructor_id is not None:
        name = problem.instructor(instructor_id).name
        return f"Relaxação mínima: aliviar a carga/indisponibilidade do docente {name}."
    if reason == "turma_ocupada":
        return "Relaxação mínima: rever a carga semanal da turma (demasiadas sessões)."
    if reason == "sem_sala":
        return f"Relaxação mínima: disponibilizar uma sala com capacidade >= {needed}."
    return "Aumentar as iterações da fase de melhoria."


@dataclass(frozen=True)
class AssignmentExplanation:
    """Justificação de uma colocação concreta (RF-7)."""

    event_id: str
    placed: bool
    course_name: str
    detail: str
    satisfies: tuple[str, ...]
    trade_offs: tuple[str, ...]


def explain_assignment(
    problem: Problem, timetable: Timetable, event_id: str
) -> AssignmentExplanation:
    """Explica porque um evento ficou no slot/sala em que está (regras que satisfaz e trade-offs)."""
    course = problem.course_of_event(event_id)
    assignment = timetable.of_event(event_id)
    if assignment is None:
        reason = explain_unplaced(problem, timetable, event_id)
        return AssignmentExplanation(
            event_id=event_id,
            placed=False,
            course_name=course.name,
            detail=f"Não colocado — {reason.detail}",
            satisfies=(),
            trade_offs=(reason.suggestion,),
        )

    instructor_id = problem.event_instructor_id(event_id)
    instructor = problem.instructor(instructor_id) if instructor_id is not None else None
    docente_label = instructor.name if instructor is not None else "a contratar"
    room = problem.room(assignment.room_id)
    needed = problem.required_capacity(event_id)
    group_names = ", ".join(problem.group(gid).name for gid in course.group_ids)

    satisfies = [
        f"Docente {instructor.name} sem outro evento sobreposto (H1)"
        if instructor is not None
        else "Sem docente atribuído (a contratar) — não impõe restrição de docente",
        f"Turma(s) {group_names} sem sobreposição (H2)",
    ]
    if room.is_virtual:
        satisfies.append(f"Sala virtual {room.name} (online) — sem restrição física (H3/H4)")
    else:
        satisfies.append(f"Sala {room.name} livre neste horário (H3)")
        satisfies.append(f"Capacidade {room.capacity} >= {needed} alunos (H4)")
    if instructor is not None and instructor.unavailability:
        satisfies.append("Fora dos slots de indisponibilidade do docente (H5)")

    trade_offs = [
        f"[{v.constraint_id}] {v.message}"
        for v in soft_violations(timetable, problem)
        if event_id in v.involved
    ]
    if not trade_offs:
        trade_offs = ["Sem penalizações diretas — colocação sem compromissos."]

    return AssignmentExplanation(
        event_id=event_id,
        placed=True,
        course_name=course.name,
        detail=f"{course.name} em {assignment.slot}, sala {room.name} (docente {docente_label}).",
        satisfies=tuple(satisfies),
        trade_offs=tuple(trade_offs),
    )


@dataclass(frozen=True)
class Blocker:
    """Um evento que ocupa o recurso na janela pedida."""

    event_id: str
    course_name: str
    movable: bool
    note: str


@dataclass(frozen=True)
class FreeRequestExplanation:
    """Contrafactual: o que seria preciso para libertar uma janela de um recurso (RF-9)."""

    resource: str
    window: str
    feasible: bool
    blockers: tuple[Blocker, ...]
    summary: str


def _has_alternative_slot(
    problem: Problem,
    occupancy: tuple[
        dict[str, list[TimeSlot]], dict[str, list[TimeSlot]], dict[str, list[TimeSlot]]
    ],
    event_id: str,
    avoid: TimeSlot,
    days: tuple[Day, ...],
    first_start: time,
    last_start: time,
    step_minutes: int,
    day_end: time,
) -> bool:
    """Existe um slot viável para o evento FORA da janela ``avoid``?"""
    room_busy, instructor_busy, group_busy = occupancy
    course = problem.course_of_event(event_id)
    instructor_id = problem.event_instructor_id(event_id)
    instructor = problem.instructor(instructor_id) if instructor_id is not None else None
    needed = problem.required_capacity(event_id)
    features = problem.event_required_features(event_id)
    shift_window = problem.shift_window(course.shift) if course.shift else None
    group_ids = problem.event_group_ids(event_id)
    has_virtual = any(r.is_virtual for r in problem.rooms)

    duration = problem.event_duration(event_id)
    for day, start in build_start_grid(days, first_start, last_start, step_minutes):
        end = add_minutes(start, duration)
        if end is None or end > day_end:
            continue
        slot = TimeSlot(day=day, start=start, end=end)
        if slot.overlaps(avoid):
            continue
        # Mesmas regras de viabilidade do motor que explain_unplaced: janela do regime (H6) e
        # sábado (H9) são filtrados aqui; features e indisponibilidade de sala, na seleção abaixo.
        if day == Day.SATURDAY and not course.saturday:
            continue
        if shift_window is not None and not shift_window.contains(slot):
            continue
        if instructor is not None and any(slot.overlaps(b) for b in instructor.unavailability):
            continue
        if instructor_id is not None and any(
            slot.overlaps(b) for b in instructor_busy[instructor_id]
        ):
            continue
        if any(slot.overlaps(b) for gid in group_ids for b in group_busy[gid]):
            continue
        if (problem.event_online(event_id) or problem.programme_online(course.programme, day)) and has_virtual:
            return True
        if any(
            not r.is_virtual
            and features <= r.features
            and r.capacity >= needed
            and not any(slot.overlaps(b) for b in room_busy[r.id])
            and not any(slot.overlaps(b) for b in r.unavailability)
            for r in problem.rooms
        ):
            return True
    return False


def explain_free_request(
    problem: Problem,
    timetable: Timetable,
    window: TimeSlot,
    *,
    group_id: str | None = None,
    instructor_id: str | None = None,
    days: tuple[Day, ...] = DEFAULT_DAYS,
    first_start: time = time(8, 0),
    last_start: time = time(22, 0),
    step_minutes: int = 30,
    day_end: time = time(23, 0),
) -> FreeRequestExplanation:
    """Explica o que seria preciso para libertar ``window`` de uma turma ou docente.

    Responde a perguntas do tipo "porque não posso ter sexta à tarde livre?": identifica as
    aulas que ocupam o recurso nessa janela e, para cada uma, se poderia mudar para outro
    horário. A janela só é libertável se todas as aulas-bottleneck tiverem alternativa.
    """
    if (group_id is None) == (instructor_id is None):
        raise ValueError("Indique exatamente um de group_id ou instructor_id.")

    if group_id is not None:
        resource = f"turma {problem.group(group_id).name}"
    else:
        assert instructor_id is not None
        resource = f"docente {problem.instructor(instructor_id).name}"

    blockers: list[Blocker] = []
    for assignment in timetable.assignments:
        course = problem.course_of_event(assignment.event_id)
        belongs = (instructor_id is not None and course.instructor_id == instructor_id) or (
            group_id is not None and group_id in course.group_ids
        )
        if belongs and assignment.slot.overlaps(window):
            occ = _occupancy(timetable, problem, exclude=frozenset({assignment.event_id}))
            movable = _has_alternative_slot(
                problem,
                occ,
                assignment.event_id,
                window,
                days,
                first_start,
                last_start,
                step_minutes,
                day_end,
            )
            blockers.append(
                Blocker(
                    event_id=assignment.event_id,
                    course_name=course.name,
                    movable=movable,
                    note="pode mudar para outro horário"
                    if movable
                    else "sem alternativa (bottleneck)",
                )
            )

    stuck = [b for b in blockers if not b.movable]
    feasible = not stuck
    if not blockers:
        summary = f"A {resource} já tem {window} livre — nada a mover."
    elif feasible:
        summary = (
            f"Para libertar {window} da {resource}, bastaria mover {len(blockers)} aula(s), "
            "todas com alternativa viável."
        )
    else:
        summary = (
            f"Não é possível libertar totalmente {window} da {resource}: "
            f"{len(stuck)} aula(s) sem alternativa (bottleneck)."
        )
    return FreeRequestExplanation(
        resource=resource,
        window=str(window),
        feasible=feasible,
        blockers=tuple(blockers),
        summary=summary,
    )


def diagnose(problem: Problem, timetable: Timetable) -> Diagnosis:
    """Diagnóstico completo: viabilidade, penalização soft e eventos não colocados."""
    placed_ids = {a.event_id for a in timetable.assignments}
    unplaced = tuple(
        explain_unplaced(problem, timetable, e.id) for e in problem.events if e.id not in placed_ids
    )
    hard = hard_breakdown(timetable, problem)
    return Diagnosis(
        total_events=len(problem.events),
        placed=len(placed_ids),
        hard_violations=sum(h.count for h in hard),
        soft_total=sum(v.penalty for v in soft_violations(timetable, problem)),
        soft_breakdown=tuple(soft_breakdown(timetable, problem)),
        unplaced_reasons=unplaced,
        hard_breakdown=tuple(hard),
    )
