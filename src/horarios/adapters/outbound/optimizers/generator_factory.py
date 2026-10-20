"""Escolha do motor de geração por nome (para a CLI e o estudo comparativo).

O orçamento de iterações e a seed são parâmetros explícitos: o estudo multi-seed constrói um
motor por seed (``for seed in seeds: make_generator("hybrid", iterations=b, seed=seed)``), em vez
de reutilizar um único objeto — o Simulated Annealing cria um ``random.Random(seed)`` novo em cada
``optimize()``, pelo que reutilizar o mesmo objeto daria execuções idênticas.
"""

from __future__ import annotations

from horarios.application.ports.outbound.timetable_generator import TimetableGenerator


def make_generator(kind: str, *, iterations: int = 4000, seed: int = 42) -> TimetableGenerator:
    """Devolve o motor correspondente ao nome dado, configurado com ``iterations`` e ``seed``.

    - ``greedy``: só a fase construtiva (determinística; ignora ``iterations``/``seed``).
    - ``hybrid`` (ou ``sa``/``greedy-sa``): Greedy + Simulated Annealing — o motor de referência.
    """
    normalized = kind.lower()
    if normalized == "greedy":
        from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator

        return GreedyConstructiveGenerator()
    if normalized in {"hybrid", "sa", "greedy-sa"}:
        from horarios.adapters.outbound.optimizers.hybrid import HybridConstructiveAnnealing

        return HybridConstructiveAnnealing(max_iterations=iterations, seed=seed)
    raise ValueError(f"Motor desconhecido: {kind!r} (use greedy|hybrid).")
