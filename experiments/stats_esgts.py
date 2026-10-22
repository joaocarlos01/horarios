"""Estatísticas sobre a matriz ESGTS (30 seeds x 5 orçamentos) — pedido pelo guia da profª.

Friedman entre orçamentos (blocos = seeds), Wilcoxon par-a-par (consecutivos) com Holm,
A12 (Vargha-Delaney), e mediana [IQR] por orçamento. Lê benchmarks/esgts/runs.csv.
"""
from __future__ import annotations

import os as _os
import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(ROOT / "src"))

import csv
import statistics as st

from scipy.stats import friedmanchisquare, wilcoxon

BUDGETS = (1000, 5000, 10000, 20000, 50000)
rows = list(csv.DictReader(open(str(ROOT / "benchmarks/esgts/runs.csv"), encoding="utf-8")))


def by_budget(metric: str) -> dict[int, list[float]]:
    out: dict[int, list[float]] = {}
    for b in BUDGETS:
        rs = sorted((r for r in rows if r["config"] == f"iters={b}"), key=lambda r: int(r["seed"]))
        out[b] = [float(r[metric]) for r in rs]
    return out


def a12(x: list[float], y: list[float]) -> float:
    """P(X<Y) + 0.5 P(X=Y): quão frequentemente y (orçamento maior) melhora x. <0.5 = y melhor em soft."""
    gt = sum(1 for a in x for b in y if a < b)
    eq = sum(1 for a in x for b in y if a == b)
    return (gt + 0.5 * eq) / (len(x) * len(y))


def iqr(v: list[float]) -> float:
    q = statistics_quantiles(v)
    return q[2] - q[0]


def statistics_quantiles(v: list[float]) -> list[float]:
    return st.quantiles(v, n=4, method="inclusive")


soft = by_budget("soft_total")
placed = by_budget("placed")

print("=== Soft penalty por orçamento (n=30) ===")
print(f"{'iters':>7} {'mean':>7} {'sd':>6} {'median':>7} {'IQR':>6} {'min':>5} {'max':>5}")
for b in BUDGETS:
    v = soft[b]
    q = statistics_quantiles(v)
    print(f"{b:>7} {st.mean(v):7.1f} {st.stdev(v):6.2f} {st.median(v):7.1f} {q[2]-q[0]:6.2f} {min(v):5.0f} {max(v):5.0f}")

print("\n=== Placed por orçamento ===")
for b in BUDGETS:
    v = placed[b]
    n408 = sum(1 for p in v if p == 408)
    print(f"iters={b:>6}: median={st.median(v):.0f} IQR=[{statistics_quantiles(v)[0]:.0f},{statistics_quantiles(v)[2]:.0f}] | 408 em {n408}/30")

print("\n=== Friedman (soft) entre os 5 orçamentos, blocos=seeds ===")
chi, p = friedmanchisquare(*[soft[b] for b in BUDGETS])
print(f"chi2={chi:.2f}  p={p:.3e}")
chi_pl, p_pl = friedmanchisquare(*[placed[b] for b in BUDGETS])
print(f"placed: chi2={chi_pl:.2f}  p={p_pl:.3e}")

print("\n=== Wilcoxon par-a-par (orçamentos consecutivos) + Holm, A12 (soft) ===")
pairs = [(5000, 1000), (10000, 5000), (20000, 10000), (50000, 20000)]
raw = []
for hi, lo in pairs:
    stat, p = wilcoxon(soft[hi], soft[lo])
    a = a12(soft[lo], soft[hi])  # P(soft_lo < soft_hi): esperamos baixo (hi melhora)
    raw.append((f"SA-{hi//1000}k vs SA-{lo//1000}k", p, a))
# Holm
order = sorted(range(len(raw)), key=lambda i: raw[i][1])
m = len(raw)
holm = [0.0] * m
for rank, i in enumerate(order):
    holm[i] = min(1.0, raw[i][1] * (m - rank))
# enforce monotonicidade
cummax = 0.0
for rank, i in enumerate(order):
    cummax = max(cummax, holm[i]); holm[i] = cummax
for i, (name, p, a) in enumerate(raw):
    print(f"{name:20} p={p:.3e}  p_holm={holm[i]:.3e}  A12(soft_lo<soft_hi)={a:.3f}")
print("\n(A12 ~1.0 => orçamento maior melhora o soft de forma consistente)")
