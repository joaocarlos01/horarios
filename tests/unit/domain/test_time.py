"""Testes do value object TimeSlot e do enum Day."""

from __future__ import annotations

from datetime import time

import pytest
from pydantic import ValidationError

from horarios.domain.model import Day, TimeSlot


def slot(day: Day, h1: int, m1: int, h2: int, m2: int) -> TimeSlot:
    return TimeSlot(day=day, start=time(h1, m1), end=time(h2, m2))


class TestTimeSlot:
    def test_duration_minutes(self) -> None:
        assert slot(Day.MONDAY, 9, 0, 10, 30).duration_minutes == 90

    def test_rejects_non_positive_interval(self) -> None:
        with pytest.raises(ValidationError):
            slot(Day.MONDAY, 10, 0, 9, 0)

    def test_overlap_same_day(self) -> None:
        a = slot(Day.MONDAY, 9, 0, 10, 30)
        b = slot(Day.MONDAY, 10, 0, 11, 0)
        assert a.overlaps(b)
        assert b.overlaps(a)

    def test_no_overlap_when_adjacent(self) -> None:
        a = slot(Day.MONDAY, 9, 0, 10, 0)
        b = slot(Day.MONDAY, 10, 0, 11, 0)
        assert not a.overlaps(b)

    def test_no_overlap_different_days(self) -> None:
        a = slot(Day.MONDAY, 9, 0, 11, 0)
        b = slot(Day.TUESDAY, 9, 0, 11, 0)
        assert not a.overlaps(b)

    def test_is_hashable_and_frozen(self) -> None:
        a = slot(Day.MONDAY, 9, 0, 10, 0)
        assert a in {a}
        with pytest.raises(ValidationError):
            a.day = Day.TUESDAY  # type: ignore[misc]


def test_day_pt_label() -> None:
    assert Day.MONDAY.pt_label == "Segunda"
    assert Day.SATURDAY.pt_label == "Sábado"
