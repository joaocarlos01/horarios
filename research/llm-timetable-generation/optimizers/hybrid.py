"""Motor híbrido Greedy + Simulated Annealing exposto como ``TimetableGenerator``.

Encapsula a sequência fase construtiva -> fase de melhoria num único gerador, para poder ser
comparado uniformemente com os motores por LLM (Engine A e Engine B) no estudo comparativo.
"""

from __future__ import annotations

from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
from horarios.adapters.outbound.optimizers.simulated_annealing import SimulatedAnnealingOptimizer
from horarios.application.ports.outbound.timetable_generator import GenerationResult
from horarios.domain.model import Problem


class HybridConstructiveAnnealing:
    """Greedy (construção) + Simulated Annealing (melhoria), apresentados como um só motor."""

    def __init__(self, *, max_iterations: int = 4000, seed: int = 42) -> None:
        self._generator = GreedyConstructiveGenerator()
        self._optimizer = SimulatedAnnealingOptimizer(max_iterations=max_iterations, seed=seed)

    def generate(self, problem: Problem) -> GenerationResult:
        initial = self._generator.generate(problem)
        result = self._optimizer.optimize(problem, initial.timetable)
        return GenerationResult(timetable=result.timetable, unplaced=result.unplaced)
