"""Value objects de tempo: dia da semana e intervalo horário (``TimeSlot``).

Os horários reais da ESGTS não usam uma grelha de períodos fixos: cada sessão tem
início e fim próprios. Por isso ``TimeSlot`` modela um **intervalo**, e o conflito
entre dois slots é determinado por *sobreposição* temporal no mesmo dia.
"""

from __future__ import annotations

from datetime import time
from enum import IntEnum

from pydantic import BaseModel, ConfigDict, model_validator


class Day(IntEnum):
    """Dia da semana (numeração ISO: segunda = 1 ... domingo = 7)."""

    MONDAY = 1
    TUESDAY = 2
    WEDNESDAY = 3
    THURSDAY = 4
    FRIDAY = 5
    SATURDAY = 6
    SUNDAY = 7

    @property
    def pt_label(self) -> str:
        """Nome do dia em português, para apresentação ao utilizador."""
        return _PT_LABELS[self]


_PT_LABELS: dict[Day, str] = {
    Day.MONDAY: "Segunda",
    Day.TUESDAY: "Terça",
    Day.WEDNESDAY: "Quarta",
    Day.THURSDAY: "Quinta",
    Day.FRIDAY: "Sexta",
    Day.SATURDAY: "Sábado",
    Day.SUNDAY: "Domingo",
}


def _minutes(t: time) -> int:
    return t.hour * 60 + t.minute


class TimeSlot(BaseModel):
    """Intervalo de tempo num dado dia da semana.

    Imutável e *hashable*, para poder integrar conjuntos (ex.: indisponibilidades).
    """

    model_config = ConfigDict(frozen=True)

    day: Day
    start: time
    end: time

    @model_validator(mode="after")
    def _check_interval(self) -> TimeSlot:
        if _minutes(self.start) >= _minutes(self.end):
            raise ValueError(f"início ({self.start}) deve ser anterior ao fim ({self.end})")
        return self

    @property
    def duration_minutes(self) -> int:
        """Duração do intervalo em minutos."""
        return _minutes(self.end) - _minutes(self.start)

    def overlaps(self, other: TimeSlot) -> bool:
        """Verdadeiro se os dois slots se sobrepõem no tempo, no mesmo dia."""
        if self.day != other.day:
            return False
        return _minutes(self.start) < _minutes(other.end) and _minutes(other.start) < _minutes(
            self.end
        )

    def __str__(self) -> str:
        return f"{self.day.pt_label} {self.start:%H:%M}-{self.end:%H:%M}"
