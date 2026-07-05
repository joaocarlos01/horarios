"""O ``Problem``: a instância do UCTP a resolver (o *input*).

Agrega todos os recursos, eventos e slots candidatos. É puramente dados — não conhece
restrições nem algoritmos (essas vivem em ``domain.constraints`` e nos adapters de
otimização). Expõe índices por ``id`` para consulta eficiente pelas outras camadas.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, PrivateAttr

from horarios.domain.model.courses import Course, Event
from horarios.domain.model.resources import Instructor, Room, StudentGroup
from horarios.domain.model.time import TimeSlot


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

    _rooms_by_id: dict[str, Room] = PrivateAttr(default_factory=dict)
    _instructors_by_id: dict[str, Instructor] = PrivateAttr(default_factory=dict)
    _groups_by_id: dict[str, StudentGroup] = PrivateAttr(default_factory=dict)
    _courses_by_id: dict[str, Course] = PrivateAttr(default_factory=dict)
    _events_by_id: dict[str, Event] = PrivateAttr(default_factory=dict)

    def model_post_init(self, __context: object) -> None:
        self._rooms_by_id = {r.id: r for r in self.rooms}
        self._instructors_by_id = {i.id: i for i in self.instructors}
        self._groups_by_id = {g.id: g for g in self.groups}
        self._courses_by_id = {c.id: c for c in self.courses}
        self._events_by_id = {e.id: e for e in self.events}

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

    def required_capacity(self, event_id: str) -> int:
        """Nº de alunos do evento = soma das dimensões das turmas da sua disciplina."""
        course = self.course_of_event(event_id)
        return sum(self._groups_by_id[gid].size for gid in course.group_ids)
