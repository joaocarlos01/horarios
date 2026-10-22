"""Convergência (anytime) do SA na instância ESGTS: 10 seeds a 20k, traço a cada 100 iter.

Agrega a mediana e o IQR do melhor soft e dos eventos colocados ao longo das iterações.
Grava benchmarks/esgts/convergence.csv e a figura convergence.pdf/.png.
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

BUDGET, SEEDS, EVERY, UNPLACED_PEN = 20000, tuple(range(1, 11)), 100, 20.0
_P = None


def _init():
    global _P
    load_dotenv(str(ROOT / ".env"))
    from horarios.adapters.outbound.persistence.sql.engine import make_engine, make_session_factory
    from horarios.adapters.outbound.persistence.sql.problem_repository import SqlProblemRepository
    _P = SqlProblemRepository(make_session_factory(make_engine())).load(1)


def _run(seed: int):
    from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
    from horarios.adapters.outbound.optimizers.simulated_annealing import SimulatedAnnealingOptimizer
    g = GreedyConstructiveGenerator().generate(_P)
    trace: list = []
    SimulatedAnnealingOptimizer(max_iterations=BUDGET, seed=seed).optimize(
        _P, g.timetable, trace=trace, trace_every=EVERY)
    n = len(_P.events)
    # (iter, best_soft, best_placed): best_soft = best_obj - pen*(n - best_placed)
    return [(it, bobj - UNPLACED_PEN * (n - bpl), bpl) for (it, _t, _c, bobj, _p, bpl) in trace]


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=10, initializer=_init) as pool:
        traces = list(pool.map(_run, SEEDS))
    iters = [row[0] for row in traces[0]]
    rows = []
    for i, it in enumerate(iters):
        softs = sorted(tr[i][1] for tr in traces)
        placed = sorted(tr[i][2] for tr in traces)
        q = st.quantiles(softs, n=4, method="inclusive")
        rows.append((it, st.median(softs), q[0], q[2], st.median(placed), min(placed), max(placed)))
    out = str(ROOT / "benchmarks/esgts/convergence.csv")
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["iter", "soft_median", "soft_q1", "soft_q3", "placed_median", "placed_min", "placed_max"])
        w.writerows(rows)
    print("CSV:", out, "| pontos:", len(rows), flush=True)
    print(f"início: soft_med={rows[0][1]:.0f} placed_med={rows[0][4]:.0f} | "
          f"fim: soft_med={rows[-1][1]:.0f} placed_med={rows[-1][4]:.0f}", flush=True)
    # metade do ganho a que iteração?
    s0, sf = rows[0][1], rows[-1][1]
    half = next((it for it, sm, *_ in rows if sm <= s0 - 0.5 * (s0 - sf)), None)
    print(f"50% do ganho de soft atingido a ~{half} iterações", flush=True)

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax1 = plt.subplots(figsize=(6, 3.6))
    its = [r[0] for r in rows]
    ax1.plot(its, [r[1] for r in rows], color="#1f4e79", label="soft (median)")
    ax1.fill_between(its, [r[2] for r in rows], [r[3] for r in rows], color="#1f4e79", alpha=0.18, label="IQR")
    ax1.set_xlabel("iteration"); ax1.set_ylabel("best soft penalty")
    ax2 = ax1.twinx()
    ax2.plot(its, [r[4] for r in rows], color="#c55a11", linestyle="--", label="events placed (median)")
    ax2.set_ylabel("events placed"); ax2.set_ylim(400, 409)
    l1, lb1 = ax1.get_legend_handles_labels(); l2, lb2 = ax2.get_legend_handles_labels()
    ax1.legend(l1 + l2, lb1 + lb2, fontsize=8, loc="upper right")
    fig.tight_layout()
    fig.savefig(str(ROOT / "benchmarks/esgts/convergence.pdf"))
    fig.savefig(str(ROOT / "benchmarks/esgts/convergence.png"), dpi=140)
    print("figura: benchmarks/esgts/convergence.pdf (+.png)", flush=True)
