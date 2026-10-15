"""Persistência de versões de horários (B1a): round-trip, árvore de versões e remoção."""

from __future__ import annotations

from datetime import time

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from horarios.adapters.outbound.persistence.sql import models
from horarios.adapters.outbound.persistence.sql.models import Base
from horarios.adapters.outbound.persistence.sql.timetable_repository import SqlTimetableRepository
from horarios.domain.model import Assignment, Day, TimeSlot, Timetable


def _setup() -> tuple[SqlTimetableRepository, sessionmaker, int]:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    with factory() as session:
        prob = models.Problem(name="P")
        session.add(prob)
        session.flush()
        pid = prob.id
        session.commit()
    return SqlTimetableRepository(factory), factory, pid


def _timetable() -> Timetable:
    return Timetable(
        assignments=(
            Assignment(
                event_id="MAT#T0s0",
                room_id="A1",
                slot=TimeSlot(day=Day(1), start=time(9, 0), end=time(10, 30)),
            ),
            Assignment(
                event_id="MAT#T0s1",
                room_id="VIRTUAL",
                slot=TimeSlot(day=Day(3), start=time(11, 0), end=time(12, 0)),
            ),
        )
    )


def test_save_and_load_round_trips_assignments() -> None:
    repo, _factory, pid = _setup()

    vid = repo.save(
        pid, _timetable(), name="Base", kind="generated",
        hard_violations=0, soft_penalty=1.5, placed=2, total_events=2,
    )

    loaded = repo.load(vid)
    assert len(loaded) == 2
    a = loaded.of_event("MAT#T0s0")
    assert a is not None
    assert a.room_id == "A1"
    assert a.slot.day == Day(1)
    assert a.slot.start == time(9, 0)
    assert a.slot.end == time(10, 30)
    assert loaded.of_event("MAT#T0s1").room_id == "VIRTUAL"  # type: ignore[union-attr]


def test_version_tree_and_metadata() -> None:
    repo, _factory, pid = _setup()

    root = repo.save(pid, _timetable(), name="Base", kind="generated",
                     hard_violations=0, soft_penalty=1.5, placed=2, total_events=2)
    child = repo.save(pid, _timetable(), name="Cenário", kind="scenario", parent_id=root,
                      hard_violations=0, soft_penalty=2.0, placed=2, total_events=2)

    metas = repo.list_versions(pid)
    assert [m.id for m in metas] == [child, root]  # mais recente primeiro

    cm = repo.get_meta(child)
    assert cm.parent_id == root
    assert cm.kind == "scenario"
    assert cm.name == "Cenário"
    assert cm.soft_penalty == 2.0
    assert cm.created_at is not None


def test_delete_removes_version_and_assignments() -> None:
    repo, factory, pid = _setup()

    root = repo.save(pid, _timetable(), name="Base")
    child = repo.save(pid, _timetable(), name="Cenário", parent_id=root)

    repo.delete(child)

    assert [m.id for m in repo.list_versions(pid)] == [root]
    with factory() as session:
        remaining = session.scalars(
            select(models.Assignment).where(models.Assignment.timetable_id == child)
        ).all()
        assert remaining == []


def test_load_missing_raises() -> None:
    repo, _factory, _pid = _setup()
    with pytest.raises(LookupError):
        repo.load(9999)
