"""Engine A — geração direta do horário por LLM (sem solver).

Pede ao LLM local (via Ollama) que devolva **diretamente** as colocações em JSON. É a
abordagem que a literatura mostra ser frágil em instâncias reais — sem garantia de viabilidade,
com tendência a "alucinar" sobreposições. Serve de termo de comparação no estudo, ao lado do
motor Greedy+SA e do engine code-gen. Implementa o port ``TimetableGenerator``.

Robusto por design: qualquer falha (Ollama em baixo, resposta ilegível) devolve um horário
vazio com todos os eventos por colocar, em vez de rebentar.
"""

from __future__ import annotations

from collections.abc import Callable

from horarios.adapters.outbound.llm.ollama_client import ollama_generate
from horarios.adapters.outbound.optimizers.llm_instance_codec import (
    GridSpec,
    parse_solution,
    problem_to_json,
)
from horarios.application.ports.outbound.timetable_generator import GenerationResult
from horarios.domain.model import Problem, Timetable

_SYSTEM = (
    "You are an expert academic timetabling solver. You receive a problem instance as JSON and "
    "must assign every event to a day, a start time and a room. Hard rules you MUST respect: "
    "(H1) an instructor never has two overlapping events; (H2) a student group never has two "
    "overlapping events; (H3) a physical room hosts at most one event at a time; (H4) the room "
    "capacity must be >= the event size; (H5) never place an event during the instructor's "
    "unavailable periods. Online events must use the virtual room. Allowed start times: for each "
    "day in 'days', from 'first_start' to 'last_start' in 'step_minutes' steps; a session lasts "
    "'session_minutes' and must end no later than 'day_end'. Reply with ONLY a JSON object of the "
    'form {"assignments":[{"event_id":"...","day":1,"start":"HH:MM","room_id":"..."}]} covering '
    "every event. No explanations, no markdown."
)

_PROMPT = (
    "Solve this timetabling instance. Assign all {n} events, one entry per event.\n\n"
    "INSTANCE:\n{instance}\n\n"
    "Return only the JSON object with the assignments."
)


class LLMDirectGenerator:
    """Gera o horário pedindo as colocações diretamente ao LLM (Engine A)."""

    def __init__(
        self,
        *,
        generate: Callable[[str], str] | None = None,
        grid: GridSpec | None = None,
        num_predict: int = 8192,
    ) -> None:
        self._grid = grid or GridSpec()
        self._num_predict = num_predict
        self._generate = generate or self._default_generate

    def _default_generate(self, prompt: str) -> str:
        return ollama_generate(
            prompt, system=_SYSTEM, temperature=0.0, num_predict=self._num_predict
        )

    def generate(self, problem: Problem) -> GenerationResult:
        instance = problem_to_json(problem, self._grid)
        prompt = _PROMPT.format(n=len(problem.events), instance=instance)
        try:
            raw = self._generate(prompt)
        except Exception:
            return GenerationResult(Timetable(), tuple(e.id for e in problem.events))
        return parse_solution(problem, raw, self._grid)
