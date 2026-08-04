"""Testes do Engine B (LLM→OR-Tools) com um runner e um LLM *fake* injetados.

Não dependem do Docker nem do Ollama: um ``FakeRunner`` devolve resultados controlados e o
``generate`` injetado devolve blocos de código canónicos. Validam o parsing, o loop de
reparação e a robustez. A execução real no sandbox é coberta por um teste de integração.
"""

from __future__ import annotations

from horarios.adapters.outbound.optimizers.code_sandbox import RunOutcome
from horarios.adapters.outbound.optimizers.llm_codegen_generator import (
    LLMCodegenGenerator,
    _extract_code,
)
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

_SOLUTION = (
    '{"assignments":['
    '{"event_id":"c1#1","day":1,"start":"09:00","room_id":"r1"},'
    '{"event_id":"c2#1","day":1,"start":"09:00","room_id":"r2"}'
    "]}"
)

_CODE_REPLY = "```python\nimport json\nfrom ortools.sat.python import cp_model\n```"


class _FakeRunner:
    """Runner que devolve uma sequência pré-definida de ``RunOutcome``."""

    def __init__(self, outcomes: list[RunOutcome]) -> None:
        self._outcomes = outcomes
        self.calls = 0
        self.codes: list[str] = []

    def run(self, code: str, problem_json: str) -> RunOutcome:
        self.codes.append(code)
        outcome = self._outcomes[min(self.calls, len(self._outcomes) - 1)]
        self.calls += 1
        return outcome


def test_codegen_parses_solution_from_runner() -> None:
    runner = _FakeRunner([RunOutcome(_SOLUTION, None)])
    gen = LLMCodegenGenerator(runner=runner, generate=lambda _p: _CODE_REPLY, max_repair=0)

    result = gen.generate(_PROBLEM)

    assert result.placed == 2
    assert hard_violations(result.timetable, _PROBLEM) == []
    assert runner.calls == 1


def test_codegen_repairs_on_error_then_succeeds() -> None:
    runner = _FakeRunner([RunOutcome(None, "NameError: boom"), RunOutcome(_SOLUTION, None)])
    prompts: list[str] = []

    def gen_fn(prompt: str) -> str:
        prompts.append(prompt)
        return _CODE_REPLY

    gen = LLMCodegenGenerator(runner=runner, generate=gen_fn, max_repair=1)
    result = gen.generate(_PROBLEM)

    assert result.placed == 2
    assert runner.calls == 2
    assert len(prompts) == 2
    assert "NameError: boom" in prompts[1]  # o prompt de reparação inclui o erro


def test_codegen_gives_up_after_repairs() -> None:
    runner = _FakeRunner([RunOutcome(None, "err1"), RunOutcome(None, "err2")])
    gen = LLMCodegenGenerator(runner=runner, generate=lambda _p: _CODE_REPLY, max_repair=1)

    result = gen.generate(_PROBLEM)

    assert result.placed == 0
    assert set(result.unplaced) == {"c1#1", "c2#1"}
    assert gen.last_error == "err2"


def test_codegen_handles_missing_code_block() -> None:
    runner = _FakeRunner([RunOutcome(_SOLUTION, None)])
    gen = LLMCodegenGenerator(
        runner=runner, generate=lambda _p: "Sorry, I can't help.", max_repair=0
    )

    result = gen.generate(_PROBLEM)

    assert result.placed == 0
    assert runner.calls == 0  # sem código, o sandbox nem é invocado


def test_extract_code_from_fence() -> None:
    assert _extract_code("blah\n```python\nx = 1\n```\nend") == "x = 1"
    assert _extract_code("no code here") is None


def test_extract_code_tolerates_missing_closing_fence() -> None:
    # gemma abre ```python e esquece o fecho — não deve arrastar o fence para o ficheiro.
    reply = "```python\nimport json\nfrom ortools.sat.python import cp_model\nx = 1\n"
    code = _extract_code(reply)

    assert code is not None
    assert not code.startswith("`")
    assert code.endswith("x = 1")
