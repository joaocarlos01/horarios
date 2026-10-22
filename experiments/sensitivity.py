"""Sensibilidade do SA (ESGTS): grelha T0 x arrefecimento, a 10k iterações, 5 seeds por config.

O SA tem um único operador de vizinhança (realocar/colocar um evento), por isso não há ablação
de tipos de movimento. Os pesos soft não são parametrizáveis no motor atual. Varia-se o que o
motor expõe: temperatura inicial T0 e fator de arrefecimento. Grava benchmarks/esgts/sensitivity.csv.
"""
from __future__ import annotations

import os as _os
import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(ROOT / "src"))

import csv
import statistics as st
from concurrent.futures import ProcessPoolExecutor

from dotenv import load_dotenv

load_dotenv(str(ROOT / ".env"))

BUDGET, SEEDS = 10000, tuple(range(1, 6))
T0S = (2.0, 5.0, 10.0)
COOLINGS = (0.997, 0.999, 0.9995)
_P = None


def _init():
    global _P
    load_dotenv(str(ROOT / ".env"))
    from horarios.adapters.outbound.persistence.sql.engine import make_engine, make_session_factory
    from horarios.adapters.outbound.persistence.sql.problem_repository import SqlProblemRepository
    _P = SqlProblemRepository(make_session_factory(make_engine())).load(1)


def _run(args):
    t0, cooling, seed = args
    from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
    from horarios.adapters.outbound.optimizers.simulated_annealing import SimulatedAnnealingOptimizer
    from horarios.domain.services.evaluation import hard_violations, soft_penalty
    g = GreedyConstructiveGenerator().generate(_P)
    r = SimulatedAnnealingOptimizer(max_iterations=BUDGET, seed=seed,
                                    initial_temp=t0, cooling=cooling).optimize(_P, g.timetable)
    hv = len(hard_violations(r.timetable, _P))
    return (t0, cooling, seed, len(r.timetable), soft_penalty(r.timetable, _P), hv)


if __name__ == "__main__":
    jobs = [(t0, c, s) for t0 in T0S for c in COOLINGS for s in SEEDS]
    with ProcessPoolExecutor(max_workers=12, initializer=_init) as pool:
        res = list(pool.map(_run, jobs))

    out = str(ROOT / "benchmarks/esgts/sensitivity.csv")
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["t0", "cooling", "placed_median", "soft_median", "soft_min", "all_hard_valid"])
        print(f"{'T0':>4} {'cooling':>8} {'placed':>7} {'soft_med':>9} {'soft_min':>9}", flush=True)
        for t0 in T0S:
            for c in COOLINGS:
                rs = [r for r in res if r[0] == t0 and r[1] == c]
                placed = [r[3] for r in rs]; soft = [r[4] for r in rs]
                hv_ok = all(r[5] == 0 for r in rs)
                w.writerow([t0, c, st.median(placed), round(st.median(soft), 1), round(min(soft), 1), hv_ok])
                print(f"{t0:>4} {c:>8} {st.median(placed):>7.0f} {st.median(soft):>9.1f} {min(soft):>9.1f}", flush=True)
    print("CSV:", out, flush=True)
