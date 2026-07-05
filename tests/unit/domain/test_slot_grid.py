"""Testes das funções puras da grelha de slots."""

from __future__ import annotations

from datetime import time

from horarios.domain.model import Day
from horarios.domain.services.slot_grid import add_minutes, build_start_grid


def test_add_minutes() -> None:
    assert add_minutes(time(9, 0), 90) == time(10, 30)
    assert add_minutes(time(23, 30), 30) is None  # 24:00 não representável


def test_build_start_grid_size() -> None:
    grid = build_start_grid((Day.MONDAY, Day.TUESDAY), time(8, 0), time(9, 0), 30)
    # 3 inícios (08:00, 08:30, 09:00) x 2 dias = 6
    assert len(grid) == 6
    assert (Day.MONDAY, time(8, 0)) in grid
    assert (Day.TUESDAY, time(9, 0)) in grid
