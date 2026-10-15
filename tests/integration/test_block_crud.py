"""CRUD dos blocos (A6b) via ProblemDataService: audiência por tipo, PL→lab, config."""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from horarios.adapters.inbound.web.data_service import ProblemDataService
from horarios.adapters.inbound.web.schemas import (
    BlockWrite,
    ConfigDTO,
    OnlineDayDTO,
    ShiftWindowDTO,
)
from horarios.adapters.outbound.persistence.sql import models
from horarios.adapters.outbound.persistence.sql.models import Base


def _setup() -> tuple[ProblemDataService, int, int]:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    with factory() as session:
        prob = models.Problem(name="P")
        session.add(prob)
        session.flush()
        pa = models.Instructor(problem_id=prob.id, code="pa", name="Ana")
        pb = models.Instructor(problem_id=prob.id, code="pb", name="Rui")
        session.add_all([pa, pb])
        session.add_all(
            [
                models.StudentGroup(problem_id=prob.id, code="EI1-TA", name="TA",
                                    programme="EI", year=1, turno="TA", size=30),
                models.StudentGroup(problem_id=prob.id, code="EI1-TB", name="TB",
                                    programme="EI", year=1, turno="TB", size=30),
            ]
        )
        session.flush()
        course = models.Course(problem_id=prob.id, code="c", name="C", programme="EI",
                               year=1, instructor_id=pa.id, weekly_minutes=60)
        session.add(course)
        session.flush()
        pid, cid = prob.id, course.id
        session.commit()
    return ProblemDataService(factory), pid, cid


def test_block_crud_applies_audience_and_features() -> None:
    svc, _pid, cid = _setup()

    t = svc.create_block(cid, BlockWrite(kind="T", instructor_code="pa", total_minutes=240))
    assert t.kind == "T"
    assert sorted(t.group_codes) == ["EI1-TA", "EI1-TB"]  # T → todos os turnos do ano
    assert t.session_minutes == [150, 90]  # 4h empacotado

    p = svc.create_block(
        cid, BlockWrite(kind="P", instructor_code="pb", total_minutes=120, turno="TA")
    )
    assert p.instructor_code == "pb"
    assert p.group_codes == ["EI1-TA"]  # P → só o turno

    pl = svc.create_block(
        cid, BlockWrite(kind="PL", instructor_code="pb", total_minutes=60, turno="TB")
    )
    assert "laboratorio" in pl.required_features

    assert len(svc.list_blocks(cid)) == 3

    up = svc.update_block(
        p.id, BlockWrite(kind="P", instructor_code="pa", total_minutes=120, turno="TB", online=True)
    )
    assert up.instructor_code == "pa" and up.online is True
    assert up.group_codes == ["EI1-TB"]

    svc.delete_block(t.id)
    assert len(svc.list_blocks(cid)) == 2


def test_config_get_and_set() -> None:
    svc, pid, _cid = _setup()

    saved = svc.set_config(
        pid,
        ConfigDTO(
            shift_windows=[ShiftWindowDTO(shift="diurno", start="08:00", end="19:00")],
            online_days=[OnlineDayDTO(programme="MIA", day=1)],
        ),
    )
    assert saved.shift_windows[0].shift == "diurno"

    got = svc.get_config(pid)
    assert got.online_days[0].programme == "MIA"
    assert got.online_days[0].day == 1

    svc.set_config(pid, ConfigDTO())  # substitui por vazio
    assert svc.get_config(pid).shift_windows == []
