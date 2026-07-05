"""Geração da grelha de posições candidatas para colocar eventos.

O ``Problem`` não fixa uma grelha de períodos (os horários reais usam intervalos livres).
O gerador precisa, porém, de um conjunto de posições de **início** candidatas; combinando
cada início com a duração da sessão (``Course.session_minutes``) obtém-se o ``TimeSlot``.
"""

from __future__ import annotations

from datetime import time

from horarios.domain.model import Day

# A ESGTS leciona também ao Sábado (sobretudo mestrados), pelo que entra na grelha.
DEFAULT_DAYS: tuple[Day, ...] = (
    Day.MONDAY,
    Day.TUESDAY,
    Day.WEDNESDAY,
    Day.THURSDAY,
    Day.FRIDAY,
    Day.SATURDAY,
)


def add_minutes(moment: time, minutes: int) -> time | None:
    """Soma minutos a um ``time``; ``None`` se ultrapassar o fim do dia."""
    total = moment.hour * 60 + moment.minute + minutes
    if total >= 24 * 60:
        return None
    return time(total // 60, total % 60)


def build_start_grid(
    days: tuple[Day, ...],
    first_start: time,
    last_start: time,
    step_minutes: int,
) -> list[tuple[Day, time]]:
    """Posições (dia, hora de início) candidatas, de ``first_start`` a ``last_start``."""
    times: list[time] = []
    minute = first_start.hour * 60 + first_start.minute
    end_minute = last_start.hour * 60 + last_start.minute
    while minute <= end_minute:
        times.append(time(minute // 60, minute % 60))
        minute += step_minutes
    return [(day, moment) for day in days for moment in times]
