"""O horário (``Timetable``) e a sua unidade, ``Assignment``.

``Timetable`` é o *output* do motor de otimização: o conjunto de colocações de eventos
em (slot, sala). É imutável — as operações de construção devolvem novos horários, o que
mantém a reprodutibilidade e simplifica o raciocínio da camada de explicabilidade.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from horarios.domain.model.time import TimeSlot


class Assignment(BaseModel):
    """Colocação de um evento num intervalo de tempo e numa sala."""

    model_config = ConfigDict(frozen=True)

    event_id: str
    slot: TimeSlot
    room_id: str


class Timetable(BaseModel):
    """Conjunto de colocações. No máximo um ``Assignment`` por evento."""

    model_config = ConfigDict(frozen=True)

    assignments: tuple[Assignment, ...] = ()

    def of_event(self, event_id: str) -> Assignment | None:
        """A colocação do evento indicado, ou ``None`` se ainda não estiver agendado."""
        for a in self.assignments:
            if a.event_id == event_id:
                return a
        return None

    def with_assignment(self, assignment: Assignment) -> Timetable:
        """Novo horário com o evento (re)colocado; substitui colocação anterior do mesmo evento."""
        kept = tuple(a for a in self.assignments if a.event_id != assignment.event_id)
        return Timetable(assignments=(*kept, assignment))

    def without_event(self, event_id: str) -> Timetable:
        """Novo horário sem a colocação do evento indicado."""
        kept = tuple(a for a in self.assignments if a.event_id != event_id)
        return Timetable(assignments=kept)

    def __len__(self) -> int:
        return len(self.assignments)
