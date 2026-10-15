"""Ciclo de tool-calling do assistente (B4b), com um ``chat`` falso (sem Ollama)."""

from __future__ import annotations

from typing import Any

from horarios.adapters.inbound.web.agent import OllamaAgent
from horarios.adapters.inbound.web.agent_tools import ToolExecutor
from horarios.adapters.inbound.web.session import SchedulingSession
from horarios.adapters.outbound.llm.template_verbalizer import TemplateVerbalizer
from horarios.application.use_cases.assistant import Assistant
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


def _agent(
    session: SchedulingSession, chat: Any
) -> OllamaAgent:
    fallback = Assistant(session.problem, session.timetable, TemplateVerbalizer())
    return OllamaAgent(ToolExecutor(session), fallback, chat=chat)


def _tool_call(name: str, args: Any) -> dict[str, Any]:
    return {"function": {"name": name, "arguments": args}}


def test_agent_runs_read_tool_then_answers() -> None:
    session = _session()
    calls: list[list[dict[str, Any]]] = []

    def chat(messages: list[dict[str, Any]]) -> dict[str, Any]:
        calls.append(messages)
        if len(calls) == 1:
            return {"message": {"tool_calls": [_tool_call("get_diagnosis", {})]}}
        return {"message": {"content": "O horário está viável."}}

    reply = _agent(session, chat).chat("como está o horário?")
    assert reply.answer == "O horário está viável."
    assert reply.proposed_actions == []
    assert len(calls) == 2
    assert any(m.get("role") == "tool" for m in calls[1])  # facto realimentado


def test_agent_proposes_write_without_executing() -> None:
    session = _session()
    before = session.timetable

    def chat(messages: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "message": {
                "tool_calls": [
                    _tool_call(
                        "move_event",
                        {"event_id": "e1", "day": 2, "start": "09:00", "room_id": "r1"},
                    )
                ]
            }
        }

    reply = _agent(session, chat).chat("move a e1 para terça de manhã")
    assert len(reply.proposed_actions) == 1
    assert reply.proposed_actions[0].tool == "move_event"
    assert reply.proposed_actions[0].args["event_id"] == "e1"
    assert "Mover" in reply.proposed_actions[0].description
    assert session.timetable == before  # não executou nada


def test_agent_parses_string_arguments() -> None:
    session = _session()

    def chat(messages: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "message": {
                "tool_calls": [
                    _tool_call(
                        "move_event",
                        '{"event_id": "e1", "day": 3, "start": "10:00", "room_id": "r1"}',
                    )
                ]
            }
        }

    reply = _agent(session, chat).chat("move")
    assert reply.proposed_actions[0].args["day"] == 3


def test_agent_falls_back_on_error() -> None:
    session = _session()

    def chat(messages: list[dict[str, Any]]) -> dict[str, Any]:
        raise RuntimeError("ollama em baixo")

    reply = _agent(session, chat).chat("ajuda")
    assert "Posso responder" in reply.answer  # resposta determinística
    assert reply.proposed_actions == []
