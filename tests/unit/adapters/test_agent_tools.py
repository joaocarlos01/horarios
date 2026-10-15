"""Camada de ferramentas do assistente (B4a): executor determinístico, sem LLM."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from horarios.adapters.inbound.web.agent_tools import (
    WRITE_TOOLS,
    ToolExecutor,
    is_write,
    tool_schemas,
)
from horarios.adapters.inbound.web.session import SchedulingSession
from horarios.domain.model import Course, Event, Instructor, Problem, Room, StudentGroup


def _session() -> SchedulingSession:
    problem = Problem(
        rooms=(Room(id="r1", name="Sala 1", capacity=30),),
        instructors=(Instructor(id="i1", name="Ana"),),
        groups=(StudentGroup(id="g1", name="T1", size=20),),
        courses=(
            Course(id="c1", name="Álgebra", programme="P", instructor_id="i1", group_ids=("g1",)),
        ),
        events=(Event(id="e1", course_id="c1"),),
    )
    session = SchedulingSession()
    session.set_problem(problem)
    session.generate()
    return session


def test_read_tools_return_facts() -> None:
    ex = ToolExecutor(_session())
    diag = ex.execute("get_diagnosis", {})
    assert diag["placed"] == 1
    assert diag["total"] == 1
    assert diag["viable"] is True

    tt = ex.execute("describe_timetable", {})
    assert len(tt["entries"]) == 1
    assert tt["entries"][0]["event_id"] == "e1"


def test_move_event_tool_returns_result_and_conflicts() -> None:
    ex = ToolExecutor(_session())
    res = ex.execute("move_event", {"event_id": "e1", "day": 2, "start": "09:00", "room_id": "r1"})
    assert "run_result" in res
    assert "conflicts" in res


def test_missing_arg_and_unknown_tool_raise() -> None:
    ex = ToolExecutor(_session())
    with pytest.raises(HTTPException):
        ex.execute("move_event", {"event_id": "e1"})  # faltam day/start/room_id
    with pytest.raises(HTTPException):
        ex.execute("ferramenta_inexistente", {})


def test_schemas_and_write_flags() -> None:
    names = {t["function"]["name"] for t in tool_schemas()}
    assert {"get_diagnosis", "move_event", "resolve_scenario"} <= names
    assert is_write("move_event")
    assert not is_write("get_diagnosis")
    assert "save_version" in WRITE_TOOLS
