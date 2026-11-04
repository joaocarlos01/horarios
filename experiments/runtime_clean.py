"""Tempos de execução limpos (single-run, máquina sem carga) do motor na instância ESGTS.

Corre o greedy uma vez e o híbrido (greedy+SA) a cada orçamento, cronometrando
``generate``/``optimize`` isoladamente (sem a contenção da matriz paralela de 30 seeds).
Grava benchmarks/esgts/runtime_clean.csv (engine, iters, seconds).
"""
from __future__ import annotations

import csv
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dotenv import load_dotenv

load_dotenv(str(ROOT / ".env"))

from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
from horarios.adapters.outbound.optimizers.simulated_annealing import SimulatedAnnealingOptimizer
from horarios.adapters.outbound.persistence.sql.engine import make_engine, make_session_factory
from horarios.adapters.outbound.persistence.sql.problem_repository import SqlProblemRepository

BUDGETS = (1000, 5000, 10000, 20000, 50000)

p = SqlProblemRepository(make_session_factory(make_engine())).load(1)

t0 = time.perf_counter()
g = GreedyConstructiveGenerator().generate(p)
tg = time.perf_counter() - t0
print(f"greedy {tg:.2f}s", flush=True)

out = [("greedy", 0, round(tg, 2))]
for b in BUDGETS:
    t0 = time.perf_counter()
    SimulatedAnnealingOptimizer(max_iterations=b, seed=1).optimize(p, g.timetable)
    dt = time.perf_counter() - t0
    out.append(("hybrid", b, round(dt, 1)))
    print(f"hybrid {b:>6}: {dt:.1f}s", flush=True)

dest = ROOT / "benchmarks" / "esgts" / "runtime_clean.csv"
with open(dest, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["engine", "iters", "seconds"])
    w.writerows(out)
print(f"gravado {dest}", flush=True)
