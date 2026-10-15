"""Round-trip de blocos por tipologia + config (shift_windows/online_days) na persistência SQL."""

from __future__ import annotations

from datetime import time

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from horarios.adapters.outbound.persistence.sql.models import Base
from horarios.adapters.outbound.persistence.sql.problem_repository import SqlProblemRepository
from horarios.domain.model import (
    Course,
    Day,
    Instructor,
    Problem,
    ProgrammeOnlineDay,
    Room,
    ShiftWindow,
    StudentGroup,
    TeachingBlock,
)


def test_blocks_and_config_round_trip() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    repo = SqlProblemRepository(sessionmaker(engine))

    problem = Problem(
        rooms=(Room(id="r", name="R", capacity=40),),
        instructors=(Instructor(id="pa", name="Ana"), Instructor(id="pb", name="Rui")),
        groups=(StudentGroup(id="g", name="1A", size=30),),
        courses=(
            Course(
                id="c", name="C", programme="EI", year=1, instructor_id="pa", group_ids=("g",),
                blocks=(
                    TeachingBlock(kind="T", instructor_id="pa", session_minutes=(120,),
                                  group_ids=("g",)),
                    TeachingBlock(kind="PL", instructor_id="pb", session_minutes=(60, 60),
                                  group_ids=("g",), online=True,
                                  required_features=frozenset({"laboratorio"})),
                ),
            ),
        ),
        events=(),  # os eventos derivam-se ao carregar
        shift_windows=(ShiftWindow(shift="diurno", start=time(8, 0), end=time(19, 0)),),
        online_days=(ProgrammeOnlineDay(programme="MIA", day=Day.MONDAY),),
    )

    pid = repo.save("teste", problem)
    loaded = repo.load(pid)

    # config sobrevive
    assert loaded.shift_window("diurno") is not None
    assert loaded.programme_online("MIA", Day.MONDAY)

    # blocos sobrevivem, com docente/duração/online/features/audiência por bloco
    c = loaded.course("c")
    assert {b.kind for b in c.blocks} == {"T", "PL"}
    pl = next(b for b in c.blocks if b.kind == "PL")
    assert pl.instructor_id == "pb"
    assert pl.session_minutes == (60, 60)
    assert pl.online is True
    assert pl.group_ids == ("g",)
    assert "laboratorio" in pl.required_features

    # eventos gerados a partir dos blocos: T(1) + PL(2) = 3
    assert len(loaded.events) == 3
