"""Importador do template de input normalizado → ``Problem`` (Iteração 1).

Lê o workbook produzido pela extração (folhas Salas, Docentes, Indisponibilidades, Turmas,
Disciplinas) e constrói um ``Problem`` validado. Ao contrário do horário de origem, o template
é limpo e normalizado; ainda assim, valida-se a **integridade referencial** (uma disciplina
não pode apontar para um docente ou turma inexistente), levantando ``ValueError`` com um
relatório claro.

Implementa o port ``ProblemImporter``.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import openpyxl

from horarios.adapters.outbound.importers.legacy_timetable import as_int, clean_text, parse_time
from horarios.domain.model import (
    Course,
    Day,
    Event,
    Instructor,
    Problem,
    Room,
    StudentGroup,
    TimeSlot,
)
from horarios.domain.services.session_packing import pack_sessions

_DAY_FROM_PT: dict[str, Day] = {
    "seg": Day.MONDAY,
    "segunda": Day.MONDAY,
    "ter": Day.TUESDAY,
    "terca": Day.TUESDAY,
    "terça": Day.TUESDAY,
    "qua": Day.WEDNESDAY,
    "quarta": Day.WEDNESDAY,
    "qui": Day.THURSDAY,
    "quinta": Day.THURSDAY,
    "sex": Day.FRIDAY,
    "sexta": Day.FRIDAY,
    "sab": Day.SATURDAY,
    "sáb": Day.SATURDAY,
    "sabado": Day.SATURDAY,
    "sábado": Day.SATURDAY,
}


def _split(value: object) -> tuple[str, ...]:
    """Divide uma célula com lista separada por ``;`` em tuplo de strings limpas."""
    if value is None:
        return ()
    return tuple(part.strip() for part in str(value).split(";") if part.strip())


def _rows(ws: object) -> list[dict[str, object]]:
    """Lê uma folha como lista de dicionários, indexados pelo cabeçalho da 1.ª linha."""
    raw = list(ws.iter_rows(values_only=True))  # type: ignore[attr-defined]
    if not raw:
        return []
    header = [str(h).strip() if h is not None else "" for h in raw[0]]
    result: list[dict[str, object]] = []
    for row in raw[1:]:
        if all(cell is None for cell in row):
            continue
        result.append({header[i]: row[i] for i in range(min(len(header), len(row)))})
    return result


class ExcelTemplateImporter:
    """Adapter que constrói um ``Problem`` a partir do template Excel normalizado."""

    def import_problem(self, source: Path) -> Problem:
        wb = openpyxl.load_workbook(source, data_only=True)

        rooms = self._read_rooms(wb["Salas"])
        unavailability = self._read_slots_by_instructor(wb["Indisponibilidades"])
        preferences = (
            self._read_slots_by_instructor(wb["Preferencias"])
            if "Preferencias" in wb.sheetnames
            else {}
        )
        instructors = self._read_instructors(wb["Docentes"], unavailability, preferences)
        groups = self._read_groups(wb["Turmas"])
        courses, events = self._read_courses(wb["Disciplinas"])
        wb.close()

        self._validate_references(rooms, instructors, groups, courses)

        return Problem(
            rooms=rooms,
            instructors=instructors,
            groups=groups,
            courses=courses,
            events=events,
        )

    def _read_rooms(self, ws: object) -> tuple[Room, ...]:
        rooms: list[Room] = []
        for row in _rows(ws):
            code = clean_text(row.get("Código"))
            if code is None:
                continue
            virtual = str(row.get("Virtual") or "").strip().lower() in {"sim", "true", "1"}
            rooms.append(
                Room(
                    id=code,
                    name=clean_text(row.get("Nome")) or code,
                    capacity=as_int(row.get("Capacidade")) or 30,
                    features=frozenset(_split(row.get("Features"))),
                    is_virtual=virtual,
                )
            )
        return tuple(rooms)

    def _read_slots_by_instructor(self, ws: object) -> dict[str, set[TimeSlot]]:
        """Lê uma folha (Docente, Dia, Início, Fim) em slots agrupados por docente.

        Serve tanto as Indisponibilidades (hard H5) como as Preferencias (soft S1).
        """
        result: dict[str, set[TimeSlot]] = defaultdict(set)
        for row in _rows(ws):
            code = clean_text(row.get("Docente"))
            day = _DAY_FROM_PT.get(str(row.get("Dia") or "").strip().lower())
            start = parse_time(row.get("Início"))
            end = parse_time(row.get("Fim"))
            if code and day and start and end and start < end:
                result[code].add(TimeSlot(day=day, start=start, end=end))
        return result

    def _read_instructors(
        self,
        ws: object,
        unavailability: dict[str, set[TimeSlot]],
        preferences: dict[str, set[TimeSlot]],
    ) -> tuple[Instructor, ...]:
        instructors: list[Instructor] = []
        for row in _rows(ws):
            code = clean_text(row.get("Código"))
            if code is None:
                continue
            instructors.append(
                Instructor(
                    id=code,
                    name=clean_text(row.get("Nome")) or code,
                    unavailability=frozenset(unavailability.get(code, set())),
                    preferences=frozenset(preferences.get(code, set())),
                )
            )
        return tuple(instructors)

    def _read_groups(self, ws: object) -> tuple[StudentGroup, ...]:
        groups: list[StudentGroup] = []
        for row in _rows(ws):
            code = clean_text(row.get("Código"))
            if code is None:
                continue
            groups.append(
                StudentGroup(
                    id=code,
                    name=clean_text(row.get("Nome")) or code,
                    size=as_int(row.get("Dimensão")) or 30,
                )
            )
        return tuple(groups)

    def _read_courses(self, ws: object) -> tuple[tuple[Course, ...], tuple[Event, ...]]:
        courses: list[Course] = []
        events: list[Event] = []
        for row in _rows(ws):
            code = clean_text(row.get("Código"))
            instructor = clean_text(row.get("Docente"))  # None = a contratar
            if code is None:
                continue
            weekly = as_int(row.get("SessõesSemana")) or 1
            # As durações da folha excluíam o intervalo de 10 min (ex.: 80 = 90, 110 = 120);
            # arredonda cada sessão para cima ao próximo slot de 30 min (absorve o intervalo).
            per_session = as_int(row.get("DuraçãoMin")) or 60
            per_session = ((per_session + 29) // 30) * 30
            weekly_minutes = weekly * per_session
            online = str(row.get("Online") or "").strip().lower() in {"sim", "true", "1"}
            course = Course(
                id=code,
                name=clean_text(row.get("Nome")) or code,
                programme=clean_text(row.get("Curso")) or "",
                year=as_int(row.get("Ano")),
                instructor_id=instructor,
                group_ids=_split(row.get("Turmas")),
                weekly_minutes=weekly_minutes,
                online=online,
                required_features=frozenset(_split(row.get("FeaturesRequeridas"))),
            )
            courses.append(course)
            for i in range(len(pack_sessions(weekly_minutes))):
                events.append(Event(id=f"{code}#{i + 1}", course_id=code, session_index=i))
        return tuple(courses), tuple(events)

    def _validate_references(
        self,
        rooms: tuple[Room, ...],
        instructors: tuple[Instructor, ...],
        groups: tuple[StudentGroup, ...],
        courses: tuple[Course, ...],
    ) -> None:
        instructor_ids = {i.id for i in instructors}
        group_ids = {g.id for g in groups}
        errors: list[str] = []
        for course in courses:
            if course.instructor_id is not None and course.instructor_id not in instructor_ids:
                errors.append(
                    f"Disciplina '{course.id}': docente '{course.instructor_id}' inexistente."
                )
            for gid in course.group_ids:
                if gid not in group_ids:
                    errors.append(f"Disciplina '{course.id}': turma '{gid}' inexistente.")
            if not course.group_ids:
                errors.append(f"Disciplina '{course.id}': sem turmas associadas.")
        if errors:
            raise ValueError("Referências inválidas no template:\n- " + "\n- ".join(errors))
