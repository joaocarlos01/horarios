"""Importador de instâncias ITC-2007 CB-CTT (formato ``.ctt``) para o modelo de domínio.

Mapeia o benchmark *curriculum-based* (Track 3) num ``Problem`` **sem alterar o motor**:

- cada curso ``.ctt`` -> ``Course`` com um **docente único** (assim a indisponibilidade *por curso*
  passa pela restrição H5) e um bloco com nº de aulas atómicas (sessões de duração fixa);
- os conflitos passam por H2, via três tipos de grupo: um **por curso** (leva a dimensão -> H4
  capacidade), um **por docente** (docente partilhado não pode sobrepor) e um **por currículo**;
- os períodos (``Days`` x ``Periods_per_day``) mapeiam numa grelha de 60 min desde as 08:00.

Divergências assumidas (a documentar na tese): a capacidade de sala, que é *soft* no CB-CTT, fica
*hard* (H4); e o nosso objetivo *soft* (S1-S4) não coincide com o do CB-CTT (MinWorkingDays,
IsolatedLectures, RoomStability), pelo que a penalização **não é comparável ao ranking**. Serve
para demonstrar viabilidade e escala do motor em instâncias públicas reconhecidas. A
``required_capacity`` fica ligeiramente conservadora (+ nº de grupos de conflito, de dimensão 1).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from pathlib import Path

from horarios.domain.model import (
    Course,
    Day,
    Event,
    Instructor,
    Problem,
    Room,
    StudentGroup,
    TeachingBlock,
    TimeSlot,
)

_SECTIONS = {"COURSES", "ROOMS", "CURRICULA", "UNAVAILABILITY_CONSTRAINTS", "ROOM_CONSTRAINTS"}


@dataclass(frozen=True)
class CttInstance:
    """Instância CB-CTT importada + parâmetros da grelha (para configurar o motor)."""

    problem: Problem
    days: int
    periods_per_day: int


def _parse(text: str) -> tuple[dict[str, str], dict[str, list[str]]]:
    """Separa o cabeçalho (``Key: value``) das secções (COURSES, ROOMS, ...)."""
    header: dict[str, str] = {}
    sections: dict[str, list[str]] = {name: [] for name in _SECTIONS}
    current: str | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line == "END.":
            break
        name = line[:-1] if line.endswith(":") else ""
        if name in _SECTIONS:
            current = name
            continue
        if current is None:
            key, _, value = line.partition(":")
            header[key.strip()] = value.strip()
        else:
            sections[current].append(line)
    return header, sections


def _period_bounds(period: int, first: time, minutes: int) -> tuple[time, time]:
    base = datetime(2000, 1, 1, first.hour, first.minute)
    start = base + timedelta(minutes=period * minutes)
    return start.time(), (start + timedelta(minutes=minutes)).time()


def import_ctt(path: Path, *, first_start: time = time(8, 0), minutes: int = 60) -> CttInstance:
    """Lê um ficheiro ``.ctt`` e devolve a instância mapeada no nosso modelo."""
    header, sec = _parse(Path(path).read_text(encoding="utf-8"))
    days = int(header["Days"])
    ppd = int(header["Periods_per_day"])

    def slot(day_idx: int, period: int) -> TimeSlot:
        start, end = _period_bounds(period, first_start, minutes)
        return TimeSlot(day=Day(day_idx + 1), start=start, end=end)

    rooms: list[Room] = []
    for line in sec["ROOMS"]:
        parts = line.split()
        rooms.append(Room(id=parts[0], name=parts[0], capacity=int(parts[1])))

    unavailable: dict[str, set[TimeSlot]] = defaultdict(set)
    for line in sec["UNAVAILABILITY_CONSTRAINTS"]:
        cid, day_idx, period = line.split()
        unavailable[cid].add(slot(int(day_idx), int(period)))

    course_curricula: dict[str, list[str]] = defaultdict(list)
    groups: list[StudentGroup] = []
    for line in sec["CURRICULA"]:
        parts = line.split()
        qid, count = parts[0], int(parts[1])
        groups.append(StudentGroup(id=f"cur:{qid}", name=qid, size=1))
        for cid in parts[2 : 2 + count]:
            course_curricula[cid].append(f"cur:{qid}")

    instructors: list[Instructor] = []
    courses: list[Course] = []
    events: list[Event] = []
    teachers: set[str] = set()
    for line in sec["COURSES"]:
        cid, teacher, n_lectures, _min_days, n_students = line.split()
        teachers.add(teacher)
        instr_id = f"t:{cid}"  # docente único por curso -> indisponibilidade por curso via H5
        instructors.append(
            Instructor(id=instr_id, name=teacher, unavailability=frozenset(unavailable.get(cid, ())))
        )
        size_group = f"course:{cid}"
        groups.append(StudentGroup(id=size_group, name=cid, size=max(1, int(n_students))))
        group_ids = (size_group, f"teacher:{teacher}", *course_curricula.get(cid, ()))
        # CB-CTT: aulas atómicas de duração fixa -> bloco com sessões explícitas (sem empacotar).
        block = TeachingBlock(
            kind="T",
            instructor_id=instr_id,
            session_minutes=tuple([minutes] * int(n_lectures)),
            group_ids=group_ids,
        )
        courses.append(
            Course(
                id=cid,
                name=cid,
                programme=header.get("Name", "CBCTT"),
                instructor_id=instr_id,
                group_ids=group_ids,
                weekly_minutes=int(n_lectures) * minutes,
                blocks=(block,),
            )
        )
        events.extend(
            Event(id=f"{cid}#T0s{k}", course_id=cid, block_index=0, session_index=k)
            for k in range(int(n_lectures))
        )

    for teacher in sorted(teachers):  # grupo por docente (conflito de docente partilhado via H2)
        groups.append(StudentGroup(id=f"teacher:{teacher}", name=teacher, size=1))

    problem = Problem(
        rooms=tuple(rooms),
        instructors=tuple(instructors),
        groups=tuple(groups),
        courses=tuple(courses),
        events=tuple(events),
    )
    return CttInstance(problem=problem, days=days, periods_per_day=ppd)
