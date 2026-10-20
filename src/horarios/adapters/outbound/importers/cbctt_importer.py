"""Importador do benchmark CB-CTT (ITC-2007 Track 3, formato ``.ctt``).

Lê uma instância Curriculum-Based Course Timetabling e constrói um ``Problem`` **isolado**
(em memória, sem BD) para o banco de ensaios. O mapeamento é:

- curso CB-CTT (com ``L`` aulas) -> ``Course`` com um bloco de ``L`` sessões de 1 período (60 min);
- currículo -> ``StudentGroup`` (conflito = H2); docente -> ``Instructor`` (conflito = H1);
- período (dia, timeslot) -> ``TimeSlot`` de 60 min; sala -> ``Room`` (só capacidade);
- indisponibilidade por curso -> ``Course.unavailability``.

A capacidade de sala e os quatro objetivos (capacidade, dias mínimos, aulas isoladas,
estabilidade de sala) são tratados como **soft** na avaliação CB-CTT (ver
``horarios.domain.constraints.cbctt``); este importador apenas carrega os dados.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import time
from pathlib import Path

from horarios.domain.model.courses import Course, Event, TeachingBlock
from horarios.domain.model.problem import Problem
from horarios.domain.model.resources import Instructor, Room, StudentGroup
from horarios.domain.model.time import Day, TimeSlot

PERIOD_MINUTES = 60
FIRST_HOUR = 8


def period_slot(day_idx: int, period_idx: int) -> TimeSlot:
    """(dia, período) 0-indexados -> ``TimeSlot`` de 60 min a partir das 08:00."""
    start = time(FIRST_HOUR + period_idx, 0)
    end = time(FIRST_HOUR + period_idx + 1, 0)
    return TimeSlot(day=Day(day_idx + 1), start=start, end=end)


@dataclass(frozen=True)
class CbcttInstance:
    """Uma instância CB-CTT carregada: o ``Problem`` e os metadados do objetivo."""

    name: str
    problem: Problem
    days: int
    periods_per_day: int
    min_days: dict[str, int]  # dias letivos mínimos por curso (objetivo MinWorkingDays)


def _sections(text: str) -> tuple[dict[str, str], dict[str, list[str]]]:
    header: dict[str, str] = {}
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip() or line.strip() == "END.":
            continue
        if line.endswith(":") and " " not in line.strip().rstrip(":"):
            current = line.strip().rstrip(":")
            sections[current] = []
        elif current is None and ":" in line:
            key, _, value = line.partition(":")
            header[key.strip()] = value.strip()
        elif current is not None:
            sections[current].append(line.strip())
    return header, sections


def load_cbctt(path: str | Path) -> CbcttInstance:
    """Carrega uma instância ``.ctt`` do CB-CTT a partir do ficheiro."""
    text = Path(path).read_text(encoding="utf-8")
    header, sections = _sections(text)
    days = int(header["Days"])
    ppd = int(header["Periods_per_day"])

    # Cursos: "curso docente nº_aulas min_dias nº_alunos"
    teacher_of: dict[str, str] = {}
    lectures_of: dict[str, int] = {}
    students_of: dict[str, int] = {}
    min_days: dict[str, int] = {}
    order: list[str] = []
    for ln in sections.get("COURSES", []):
        cid, tid, n_lect, min_wd, n_stud = ln.split()
        teacher_of[cid] = tid
        lectures_of[cid] = int(n_lect)
        min_days[cid] = int(min_wd)
        students_of[cid] = int(n_stud)
        order.append(cid)

    rooms = tuple(
        Room(id=(parts := ln.split())[0], name=parts[0], capacity=int(parts[1]))
        for ln in sections.get("ROOMS", [])
    )
    instructors = tuple(Instructor(id=t, name=t) for t in sorted(set(teacher_of.values())))

    # Currículos: "currículo nº_membros curso1 curso2 ..."  (membro = conflito H2)
    curricula_of: dict[str, list[str]] = {c: [] for c in order}
    groups: list[StudentGroup] = []
    for ln in sections.get("CURRICULA", []):
        parts = ln.split()
        qid, members = parts[0], parts[2:]
        groups.append(StudentGroup(id=qid, name=qid, size=1))
        for c in members:
            curricula_of[c].append(qid)

    # Indisponibilidades por curso: "curso dia período"
    unavail: dict[str, set[TimeSlot]] = {c: set() for c in order}
    for ln in sections.get("UNAVAILABILITY_CONSTRAINTS", []):
        cid, d, p = ln.split()
        unavail[cid].add(period_slot(int(d), int(p)))

    courses: list[Course] = []
    events: list[Event] = []
    for cid in order:
        gids = tuple(curricula_of[cid])
        block = TeachingBlock(
            kind="L",
            instructor_id=teacher_of[cid],
            session_minutes=(PERIOD_MINUTES,) * lectures_of[cid],
            group_ids=gids,
        )
        courses.append(
            Course(
                id=cid,
                name=cid,
                programme="CBCTT",
                instructor_id=teacher_of[cid],
                group_ids=gids,
                enrollment=students_of[cid],
                saturday=True,  # CB-CTT não restringe sábado
                blocks=(block,),
                unavailability=frozenset(unavail[cid]),
            )
        )
        for i in range(lectures_of[cid]):
            events.append(Event(id=f"{cid}#{i}", course_id=cid, block_index=0, session_index=i))

    problem = Problem(
        rooms=rooms,
        instructors=instructors,
        groups=tuple(groups),
        courses=tuple(courses),
        events=tuple(events),
    )
    return CbcttInstance(
        name=header.get("Name", Path(path).stem),
        problem=problem,
        days=days,
        periods_per_day=ppd,
        min_days=min_days,
    )
