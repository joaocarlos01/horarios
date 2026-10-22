"""Re-corrida ESGTS em PARALELO (um processo por corrida). NÃO lançar sem combinar.

Uso:  python -u run_esgts_parallel.py [workers]   (default 12)
Greedy (baseline, determinístico) + Greedy+SA {1k,5k,10k,20k,50k} x 30 seeds.
Escreve uma linha de CSV por execução em benchmarks/esgts/runs.csv (esquema do C3 → resolve o D1).
"""
from __future__ import annotations

import os as _os
import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(ROOT / "src"))

import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

from dotenv import load_dotenv

load_dotenv(str(ROOT / ".env"))

from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
from horarios.adapters.outbound.optimizers.hybrid import HybridConstructiveAnnealing
from horarios.adapters.outbound.persistence.sql.engine import make_engine, make_session_factory
from horarios.adapters.outbound.persistence.sql.problem_repository import SqlProblemRepository
from horarios.application.use_cases.engine_comparison import (
    EngineReport,
    RunMetrics,
    measure_run,
    write_runs_csv,
)

OUT = str(ROOT / "benchmarks/esgts/runs.csv")
BUDGETS = (1000, 5000, 10000, 20000, 50000)
SEEDS = tuple(range(1, 31))

_PROBLEM = None  # carregado uma vez por processo (initializer)


def _init() -> None:
    global _PROBLEM
    load_dotenv(str(ROOT / ".env"))
    repo = SqlProblemRepository(make_session_factory(make_engine()))
    _PROBLEM = repo.load(1)


def _task(budget: int, seed: int) -> RunMetrics:
    engine = HybridConstructiveAnnealing(max_iterations=budget, seed=seed)
    return measure_run("hybrid", engine, _PROBLEM, seed=seed, config=f"iters={budget}")


def main() -> None:
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 12

    repo = SqlProblemRepository(make_session_factory(make_engine()))
    problem = repo.load(1)
    print(f"ESGTS: {len(problem.events)} eventos | workers={workers} | "
          f"{len(BUDGETS)*len(SEEDS)} corridas SA", flush=True)

    greedy = EngineReport("greedy", (measure_run(
        "greedy", GreedyConstructiveGenerator(), problem, seed=0, config="baseline"),))
    g = greedy.runs[0]
    print(f"GREEDY placed={g.placed}/{g.total} hard={g.hard_total} soft={g.soft_total:.0f}", flush=True)

    jobs = [(b, s) for b in BUDGETS for s in SEEDS]
    runs: list[RunMetrics] = []
    t0 = time.perf_counter()
    with ProcessPoolExecutor(max_workers=workers, initializer=_init) as pool:
        futures = {pool.submit(_task, b, s): (b, s) for b, s in jobs}
        done = 0
        for fut in as_completed(futures):
            runs.append(fut.result())
            done += 1
            if done % 15 == 0 or done == len(jobs):
                print(f"  {done}/{len(jobs)} corridas | {time.perf_counter()-t0:.0f}s", flush=True)

    # Agrupa por orçamento em EngineReports e junta o baseline Greedy.
    by_cfg: dict[str, list[RunMetrics]] = {}
    for r in runs:
        by_cfg.setdefault(r.config, []).append(r)
    reports = [greedy] + [
        EngineReport("hybrid", tuple(sorted(by_cfg[f"iters={b}"], key=lambda r: r.seed)))
        for b in BUDGETS
    ]

    import statistics as st
    for b in BUDGETS:
        rep = next(r for r in reports if r.runs and r.runs[0].config == f"iters={b}")
        soft_vals = [r.soft_total for r in rep.runs if r.hard_valid]
        print(f"HYBRID iters={b:>6}: hard_valid={sum(r.hard_valid for r in rep.runs)}/{len(rep.runs)} "
              f"| placed med={st.median(r.placed for r in rep.runs):.0f} "
              f"| soft best/mean={min(soft_vals):.0f}/{st.mean(soft_vals):.0f}", flush=True)

    n = write_runs_csv(OUT, reports)
    print(f"\nEscritas {n} linhas em {OUT} | total {time.perf_counter()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
