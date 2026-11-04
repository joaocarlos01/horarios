"""Runner do benchmark CB-CTT (ITC-2007, UD2) nas 21 instâncias.

Para cada instância corre o motor (greedy + simulated annealing) e grava o custo UD2,
as quatro componentes soft, as violações duras e, crucialmente, as AULAS COLOCADAS
(``placed``) face ao total, para certificar a completude da solução.

Config "tuned" (a usada na tese): 100k iterações, tau0=10, tau_min=0.05, cooling ajustado
ao orçamento, seed 42, grelha de 60 min com os dias/períodos declarados por cada instância,
capacidade tratada como soft (como em CB-CTT).
Grava benchmarks/itc2007_cbctt/results_placed.csv.
"""
from __future__ import annotations

import csv
import sys
import time as _t
from datetime import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from horarios.adapters.outbound.importers.cbctt_importer import load_cbctt
from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
from horarios.adapters.outbound.optimizers.simulated_annealing import SimulatedAnnealingOptimizer
from horarios.domain.constraints.cbctt import cbctt_cost, cbctt_hard_violations
from horarios.domain.model import Day

ITERS, T0, TMIN, SEED = 100000, 10.0, 0.05, 42
COOLING = (TMIN / T0) ** (1.0 / ITERS)  # temperatura chega ao mínimo no fim do orçamento
CB = ROOT / "benchmarks" / "itc2007_cbctt"

rows = []
for i in range(1, 22):
    inst = load_cbctt(str(CB / f"comp{i:02d}.ctt"))
    p = inst.problem
    D, P = inst.days, inst.periods_per_day
    grid = dict(days=tuple(Day(k + 1) for k in range(D)), first_start=time(8, 0),
                last_start=time(8 + P - 1, 0), step_minutes=60, day_end=time(8 + P, 0))
    soft_fn = lambda tt, pr: float(cbctt_cost(tt, pr, inst.min_days).total)
    g = GreedyConstructiveGenerator(enforce_capacity=False, **grid).generate(p)
    sa = SimulatedAnnealingOptimizer(enforce_capacity=False, soft_fn=soft_fn,
                                     max_iterations=ITERS, initial_temp=T0, cooling=COOLING,
                                     seed=SEED, **grid)
    t0 = _t.perf_counter()
    r = sa.optimize(p, g.timetable)
    dt = _t.perf_counter() - t0
    total = len(p.events)
    placed = len(r.timetable)
    c = cbctt_cost(r.timetable, p, inst.min_days)
    hv = cbctt_hard_violations(r.timetable, p)
    rows.append([inst.name, total, placed, hv, c.total, c.room_capacity,
                 c.min_working_days, c.isolated_lectures, c.room_stability, round(dt, 1)])
    print(f"{inst.name}: placed={placed}/{total} hard={hv} cost={c.total} t={dt:.0f}s", flush=True)

dest = CB / "results_placed.csv"
with open(dest, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["instance", "events", "placed", "hard", "our_cost", "cap",
                "min_days", "isolated", "room_stability", "time_s"])
    w.writerows(rows)
incomplete = [f"{r[0]} ({r[2]}/{r[1]})" for r in rows if r[2] < r[1]]
print(f"\nGravado {dest}", flush=True)
print(f"Instâncias com aulas por colocar: {incomplete or 'nenhuma'}", flush=True)
