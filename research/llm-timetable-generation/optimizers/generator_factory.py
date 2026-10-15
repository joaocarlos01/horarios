"""Escolha do motor de geração por nome (para a CLI e o estudo comparativo)."""

from __future__ import annotations

from horarios.application.ports.outbound.timetable_generator import TimetableGenerator


def make_generator(kind: str) -> TimetableGenerator:
    """Devolve o motor correspondente ao nome dado.

    - ``greedy``: só a fase construtiva.
    - ``hybrid`` (ou ``sa``): Greedy + Simulated Annealing — o motor de referência.
    - ``llm-direct``: Engine A (o LLM devolve o horário diretamente).
    - ``llm-codegen``: Engine B (o LLM escreve o solver OR-Tools, executado no sandbox).
    """
    normalized = kind.lower()
    if normalized == "greedy":
        from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator

        return GreedyConstructiveGenerator()
    if normalized in {"hybrid", "sa", "greedy-sa"}:
        from horarios.adapters.outbound.optimizers.hybrid import HybridConstructiveAnnealing

        return HybridConstructiveAnnealing()
    if normalized in {"llm-direct", "direct"}:
        from horarios.adapters.outbound.optimizers.llm_direct_generator import LLMDirectGenerator

        return LLMDirectGenerator()
    if normalized in {"llm-codegen", "codegen"}:
        from horarios.adapters.outbound.optimizers.llm_codegen_generator import LLMCodegenGenerator

        return LLMCodegenGenerator()
    raise ValueError(f"Motor desconhecido: {kind!r} (use greedy|hybrid|llm-direct|llm-codegen).")
