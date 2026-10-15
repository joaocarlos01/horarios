"""O ``Problem``: a instância do UCTP a resolver (o *input*).

Agrega todos os recursos, eventos e slots candidatos. É puramente dados — não conhece
restrições nem algoritmos (essas vivem em ``domain.constraints`` e nos adapters de
otimização). Expõe índices por ``id`` para consulta eficiente pelas outras camadas.
"""

from __future__ import annotations

import math

from pydantic import BaseModel, ConfigDict, PrivateAttr

from horarios.domain.model.courses import Course, Event, TeachingBlock
from horarios.domain.model.resources import Instructor, Room, StudentGroup
from horarios.domain.model.time import Day, ProgrammeOnlineDay, ShiftWindow, TimeSlot
from horarios.domain.services.session_packing import pack_sessions


class Problem(BaseModel):
    """Instância do problema de horários: recursos, eventos e slots candidatos."""

    model_config = ConfigDict(frozen=True)

    rooms: tuple[Room, ...] = ()
    instructors: tuple[Instructor, ...] = ()
    groups: tuple[StudentGroup, ...] = ()
    courses: tuple[Course, ...] = ()
    events: tuple[Event, ...] = ()
    slots: tuple[TimeSlot, ...] = ()
    """Slots candidatos onde os eventos podem ser colocados (a grelha de geração)."""
    shift_windows: tuple[ShiftWindow, ...] = ()
    """Janelas horárias por regime (diurno/pós-laboral); vazio = sem restrição de regime."""
    online_days: tuple[ProgrammeOnlineDay, ...] = ()
    """Dias da semana em que um programa é online (as aulas desse dia usam a sala virtual)."""
    daily_limits: tuple[tuple[str, int], ...] = ()
    """Limite de minutos de aulas/dia por turma, por curso (programa). Ausente = sem limite (S3)."""

    _rooms_by_id: dict[str, Room] = PrivateAttr(default_factory=dict)
    _instructors_by_id: dict[str, Instructor] = PrivateAttr(default_factory=dict)
    _groups_by_id: dict[str, StudentGroup] = PrivateAttr(default_factory=dict)
    _courses_by_id: dict[str, Course] = PrivateAttr(default_factory=dict)
    _events_by_id: dict[str, Event] = PrivateAttr(default_factory=dict)
    _shift_by_name: dict[str, ShiftWindow] = PrivateAttr(default_factory=dict)
    _online_by_programme: dict[str, frozenset[Day]] = PrivateAttr(default_factory=dict)
    _daily_limit_by_programme: dict[str, int] = PrivateAttr(default_factory=dict)
    _programme_by_group: dict[str, str] = PrivateAttr(default_factory=dict)

    def model_post_init(self, __context: object) -> None:
        self._rooms_by_id = {r.id: r for r in self.rooms}
        self._instructors_by_id = {i.id: i for i in self.instructors}
        self._groups_by_id = {g.id: g for g in self.groups}
        self._courses_by_id = {c.id: c for c in self.courses}
        self._events_by_id = {e.id: e for e in self.events}
        self._shift_by_name = {w.shift: w for w in self.shift_windows}
        online: dict[str, set[Day]] = {}
        for od in self.online_days:
            online.setdefault(od.programme, set()).add(od.day)
        self._online_by_programme = {p: frozenset(days) for p, days in online.items()}
        self._daily_limit_by_programme = dict(self.daily_limits)
        # Curso (programa) de cada turma, a partir dos eventos (apanha também subgrupos de turno).
        self._programme_by_group = {}
        for event in self.events:
            programme = self._courses_by_id[event.course_id].programme
            for gid in self.event_group_ids(event.id):
                self._programme_by_group.setdefault(gid, programme)

    def daily_limit_of_group(self, group_id: str) -> int | None:
        """Limite de minutos/dia do curso desta turma, ou ``None`` se não configurado."""
        programme = self._programme_by_group.get(group_id)
        return self._daily_limit_by_programme.get(programme) if programme else None

    def room(self, room_id: str) -> Room:
        return self._rooms_by_id[room_id]

    def instructor(self, instructor_id: str) -> Instructor:
        return self._instructors_by_id[instructor_id]

    def group(self, group_id: str) -> StudentGroup:
        return self._groups_by_id[group_id]

    def course(self, course_id: str) -> Course:
        return self._courses_by_id[course_id]

    def event(self, event_id: str) -> Event:
        return self._events_by_id[event_id]

    def course_of_event(self, event_id: str) -> Course:
        """A disciplina a que o evento pertence."""
        return self._courses_by_id[self._events_by_id[event_id].course_id]

    def block_of_event(self, event_id: str) -> TeachingBlock | None:
        """O bloco (tipologia) do evento, ou ``None`` se a disciplina for homogénea (legado)."""
        event = self._events_by_id[event_id]
        course = self._courses_by_id[event.course_id]
        if event.block_index is None or not course.blocks:
            return None
        return course.blocks[event.block_index]

    def event_duration(self, event_id: str) -> int:
        """Duração (min) do evento — da sessão do bloco, ou da carga semanal partida em sessões."""
        block = self.block_of_event(event_id)
        if block is None:
            course = self.course_of_event(event_id)
            sessions = pack_sessions(course.weekly_minutes)
            index = self._events_by_id[event_id].session_index
            return sessions[index] if index < len(sessions) else course.weekly_minutes
        return block.session_minutes[self._events_by_id[event_id].session_index]

    def event_instructor_id(self, event_id: str) -> str | None:
        """Docente efetivo do evento — do bloco (pode variar por tipo), ou o da disciplina.

        Devolve ``None`` quando não há docente atribuído ("a contratar"), quando o id não existe,
        ou quando o docente está **inativo** — nesses casos o evento não impõe H1/H5.
        """
        block = self.block_of_event(event_id)
        raw = block.instructor_id if block is not None else self.course_of_event(event_id).instructor_id
        if raw is None:
            return None
        instructor = self._instructors_by_id.get(raw)
        if instructor is None or not instructor.active:
            return None
        return raw

    def event_group_ids(self, event_id: str) -> tuple[str, ...]:
        """Turmas (audiência) do evento — do bloco, ou as da disciplina."""
        block = self.block_of_event(event_id)
        if block is not None:
            return block.group_ids
        return self.course_of_event(event_id).group_ids

    def event_online(self, event_id: str) -> bool:
        block = self.block_of_event(event_id)
        if block is not None:
            return block.online
        return self.course_of_event(event_id).online

    def event_required_features(self, event_id: str) -> frozenset[str]:
        block = self.block_of_event(event_id)
        if block is not None:
            return block.required_features
        return self.course_of_event(event_id).required_features

    def required_capacity(self, event_id: str) -> int:
        """Nº de alunos do evento.

        Com inscritos definidos na disciplina, a capacidade vem de ``enrollment`` (aula comum) ou
        ``enrollment / num_turnos`` (turno). Sem inscritos, recai no legado: soma das dimensões das
        turmas da audiência.
        """
        course = self.course_of_event(event_id)
        if course.enrollment is not None:
            block = self.block_of_event(event_id)
            n = block.num_turnos if block is not None else 1
            return math.ceil(course.enrollment / max(1, n))
        return sum(self._groups_by_id[gid].size for gid in self.event_group_ids(event_id))

    def shift_window(self, shift: str) -> ShiftWindow | None:
        """Janela horária do regime indicado, ou ``None`` se não estiver definida."""
        return self._shift_by_name.get(shift)

    def programme_online(self, programme: str, day: Day) -> bool:
        """Verdadeiro se ``day`` é um dia online do ``programme`` (aulas nesse dia são virtuais)."""
        return day in self._online_by_programme.get(programme, frozenset())
