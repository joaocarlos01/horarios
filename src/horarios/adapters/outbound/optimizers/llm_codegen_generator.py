"""Engine B — geração por LLM que escreve o código do solver (OR-Tools).

Em vez de "adivinhar" o horário, o LLM **escreve um script CP-SAT** (OR-Tools) que lê
``problem.json`` e escreve ``solution.json``. O script corre isolado num sandbox Docker
(:class:`DockerRunner`) e o resultado é lido pelo mesmo codec do Engine A. É a abordagem que
a literatura recomenda (OptiMUS, NL4Opt) e que a professora sugeriu: o LLM faz o que faz bem
(escrever lógica) e o solver garante a viabilidade.

Inclui um loop de **reparação** limitado: se o código falhar, o erro é devolvido ao LLM para
que o corrija (estilo OptiMUS). Implementa o port ``TimetableGenerator``.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from horarios.adapters.outbound.llm.ollama_client import ollama_generate
from horarios.adapters.outbound.optimizers.code_sandbox import CodeRunner, DockerRunner
from horarios.adapters.outbound.optimizers.llm_instance_codec import (
    GridSpec,
    parse_solution,
    problem_to_json,
)
from horarios.application.ports.outbound.timetable_generator import GenerationResult
from horarios.domain.model import Problem, Timetable

_SYSTEM = (
    "You are an expert operations-research engineer. You write correct, self-contained Python 3 "
    "that uses Google OR-Tools (ortools.sat.python.cp_model) to solve university course "
    "timetabling. You output ONLY one ```python code block and nothing else."
)

_CONTRACT = """\
Write a Python 3 script that solves a university timetabling instance with OR-Tools CP-SAT.

INPUT: read the file 'problem.json' in the current directory. Its schema is:
{
  "grid": {"days":[int], "first_start":"HH:MM", "last_start":"HH:MM",
           "step_minutes":int, "day_end":"HH:MM"},
  "virtual_room_id": str or null,
  "rooms":       [{"id":str,"name":str,"capacity":int,"features":[str],"is_virtual":bool}],
  "instructors": [{"id":str,"name":str,"unavailable":[{"day":int,"start":"HH:MM","end":"HH:MM"}]}],
  "groups":      [{"id":str,"name":str,"size":int}],
  "events":      [{"event_id":str,"instructor_id":str,"group_ids":[str],"size":int,
                   "session_minutes":int,"online":bool,"required_features":[str]}]
}

IMPORTANT — events are UNSCHEDULED. In the input each event has ONLY these fields: event_id,
instructor_id, group_ids, size, session_minutes, online, required_features. An event has NO
'day', NO 'start' and NO 'room'. Your model must DECIDE, for every event, exactly one day (from
grid.days), one start time (from the candidate grid below) and one room. Never read
event['day'], event['start'] or event['room'] — those keys DO NOT EXIST.

CANDIDATE SLOTS: for each day in grid.days, start times run from grid.first_start to
grid.last_start in steps of grid.step_minutes; an event lasts session_minutes and must end
no later than grid.day_end. Each event is assigned exactly one (day, start, room).

HARD CONSTRAINTS (must all hold):
- H1: an instructor never has two time-overlapping events.
- H2: a student group never has two time-overlapping events (an event belongs to all its group_ids).
- H3: a physical room hosts at most one event at a time (rooms with is_virtual=true are exempt).
- H4: room capacity >= event size.
- H5: an event must not overlap any of its instructor's 'unavailable' periods.
- Online events (online=true) must be placed in the room whose id == virtual_room_id.
- Non-online events must use a physical room whose features are a superset of required_features.

OBJECTIVE (soft, secondary to feasibility): minimise the total idle gap time inside each
group's day (time between consecutive lectures of the same group on the same day).

OUTPUT: write the file 'solution.json' with schema:
{"assignments":[{"event_id":str,"day":int,"start":"HH:MM","room_id":str}]}
Include one entry per event that you manage to place. Use a solver time limit of 20 seconds.

IMPORTANT — make the script actually run and produce the file:
- Write a TOP-LEVEL script that reads problem.json and writes solution.json at module level.
  Do NOT wrap everything in a function that is never called; if you use a function, CALL it
  at the end of the file.
- Keep the CP-SAT model COMPACT: use one IntVar per event for the chosen slot index and one
  IntVar per event for the room index (with AddAllowedAssignments / element constraints),
  instead of a 4D boolean matrix. Shorter code is less likely to be cut off.
- The script must run to completion with `python solver.py` and always create solution.json.
Print nothing else. Output ONLY the python code block."""


_FENCE_OPEN = re.compile(r"```(?:python)?[ \t]*\r?\n", re.IGNORECASE)


def _extract_code(text: str) -> str | None:
    """Extrai o código do bloco cercado, tolerando a **ausência do fence de fecho**.

    LLMs pequenos abrem ```` ```python ```` e, por vezes, esquecem-se de o fechar; nesse caso
    ficamos com tudo desde a abertura até ao fim (ou até um fecho, se existir).
    """
    opening = _FENCE_OPEN.search(text)
    if opening is not None:
        rest = text[opening.end() :]
        close = rest.find("```")
        code = rest if close == -1 else rest[:close]
        return code.strip() or None
    stripped = text.strip()
    if "import" in stripped and "cp_model" in stripped:
        return stripped
    return None


def _repair_prompt(code: str, error: str) -> str:
    return (
        "Your previous OR-Tools script did not work. Fix it so that, when run with "
        "`python solver.py`, it runs to completion and writes 'solution.json' at top level "
        "(read 'problem.json', solve, then dump the assignments). If you used a function, make "
        "sure it is actually called. Keep the code compact so it is not truncated.\n\n"
        f"ERROR / SYMPTOM:\n{error}\n\n"
        f"PREVIOUS SCRIPT:\n{code}\n\n"
        "Output ONLY the corrected python code block."
    )


class LLMCodegenGenerator:
    """Gera o horário pedindo ao LLM o código de um solver OR-Tools (Engine B)."""

    def __init__(
        self,
        *,
        runner: CodeRunner | None = None,
        generate: Callable[[str], str] | None = None,
        grid: GridSpec | None = None,
        max_repair: int = 1,
        num_predict: int = 12288,
        num_ctx: int = 16384,
        timeout: float = 600.0,
    ) -> None:
        self._runner: CodeRunner = runner or DockerRunner()
        self._grid = grid or GridSpec()
        self._num_predict = num_predict
        self._num_ctx = num_ctx
        self._timeout = timeout
        self._max_repair = max_repair
        self._generate = generate or self._default_generate
        self.last_code: str | None = None
        self.last_error: str | None = None

    def _default_generate(self, prompt: str) -> str:
        return ollama_generate(
            prompt,
            system=_SYSTEM,
            temperature=0.0,
            num_predict=self._num_predict,
            num_ctx=self._num_ctx,
            timeout=self._timeout,
        )

    def generate(self, problem: Problem) -> GenerationResult:
        problem_json = problem_to_json(problem, self._grid)
        prompt = _CONTRACT
        for _ in range(self._max_repair + 1):
            try:
                raw = self._generate(prompt)
            except Exception as exc:
                self.last_error = f"chamada ao LLM falhou: {exc}"
                break
            code = _extract_code(raw)
            if code is None:
                self.last_error = "no python code block in LLM output"
                prompt = _repair_prompt(raw, self.last_error)
                continue
            self.last_code = code
            outcome = self._runner.run(code, problem_json)
            if outcome.solution_json is not None:
                self.last_error = None
                return parse_solution(problem, outcome.solution_json, self._grid)
            self.last_error = outcome.error
            prompt = _repair_prompt(code, outcome.error or "unknown error")
        return GenerationResult(Timetable(), tuple(e.id for e in problem.events))
