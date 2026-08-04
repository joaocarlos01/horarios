"""Testes do Engine A (geração direta por LLM), com um LLM *fake* injetado.

Não dependem do Ollama: injetam ``generate`` para devolver respostas controladas e verificam
o parsing permissivo, a robustez a lixo/erros e a integração com a avaliação hard.
"""

from __future__ import annotations

from horarios.adapters.outbound.optimizers.llm_direct_generator import LLMDirectGenerator
from horarios.domain.model import Course, Event, Instructor, Problem, Room, StudentGroup
from horarios.domain.services.evaluation import hard_violations

_PROBLEM = Problem(
    rooms=(Room(id="r1", name="A", capacity=40), Room(id="r2", name="B", capacity=40)),
    instructors=(Instructor(id="i1", name="Ana"), Instructor(id="i2", name="Rui")),
    groups=(StudentGroup(id="g1", name="T1", size=30), StudentGroup(id="g2", name="T2", size=30)),
    courses=(
        Course(id="c1", name="C1", programme="P", instructor_id="i1", group_ids=("g1",)),
        Course(id="c2", name="C2", programme="P", instructor_id="i2", group_ids=("g2",)),
    ),
    events=(Event(id="c1#1", course_id="c1"), Event(id="c2#1", course_id="c2")),
)

_FEASIBLE_JSON = (
    '{"assignments":['
    '{"event_id":"c1#1","day":1,"start":"09:00","room_id":"r1"},'
    '{"event_id":"c2#1","day":1,"start":"09:00","room_id":"r2"}'
    "]}"
)


def test_direct_parses_and_places_all_events() -> None:
    result = LLMDirectGenerator(generate=lambda _p: _FEASIBLE_JSON).generate(_PROBLEM)

    assert result.placed == 2
    assert result.unplaced == ()
    assert hard_violations(result.timetable, _PROBLEM) == []


def test_direct_handles_chatty_output_with_fences() -> None:
    chatty = "Sure! Here is the schedule:\n```json\n" + _FEASIBLE_JSON + "\n```\nHope it helps!"

    result = LLMDirectGenerator(generate=lambda _p: chatty).generate(_PROBLEM)

    assert result.placed == 2


def test_direct_reports_unknown_events_as_unplaced() -> None:
    ghost = '{"assignments":[{"event_id":"ghost","day":1,"start":"09:00","room_id":"r1"}]}'

    result = LLMDirectGenerator(generate=lambda _p: ghost).generate(_PROBLEM)

    assert result.placed == 0
    assert set(result.unplaced) == {"c1#1", "c2#1"}


def test_direct_repairs_truncated_json() -> None:
    # gemma esquece-se, por vezes, do '}' final do objeto raiz — o parser deve reparar.
    truncated = _FEASIBLE_JSON[:-1]
    assert not truncated.endswith("}")

    result = LLMDirectGenerator(generate=lambda _p: truncated).generate(_PROBLEM)

    assert result.placed == 2


def test_direct_survives_garbage_output() -> None:
    result = LLMDirectGenerator(generate=lambda _p: "I cannot help with that.").generate(_PROBLEM)

    assert result.placed == 0
    assert set(result.unplaced) == {"c1#1", "c2#1"}


def test_direct_survives_llm_error() -> None:
    def boom(_prompt: str) -> str:
        raise RuntimeError("ollama down")

    result = LLMDirectGenerator(generate=boom).generate(_PROBLEM)

    assert result.placed == 0
    assert set(result.unplaced) == {"c1#1", "c2#1"}


def test_direct_detects_hallucinated_clash() -> None:
    # O LLM põe os dois eventos na MESMA sala à mesma hora: viola H3 (deteta-se na avaliação).
    clash = (
        '{"assignments":['
        '{"event_id":"c1#1","day":1,"start":"09:00","room_id":"r1"},'
        '{"event_id":"c2#1","day":1,"start":"09:00","room_id":"r1"}'
        "]}"
    )

    result = LLMDirectGenerator(generate=lambda _p: clash).generate(_PROBLEM)

    assert result.placed == 2
    assert len(hard_violations(result.timetable, _PROBLEM)) >= 1
