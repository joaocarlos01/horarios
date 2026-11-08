"""Pico de ocupação da MELHOR solução do motor (RQ1): labs e todas as salas físicas.

Corre greedy + SA (50k) na instância ESGTS, pega na melhor solução completa e mede, por slot de
30 min, quantas salas físicas (e quantos labs de computador) estão simultaneamente ocupadas.
Compara com o pico do horário manual (labs 7/7, todas 17/24). Inclui TODOS os eventos semanais
(licenciatura + mestrado modelado), ao contrário do heatmap manual, que exclui o mestrado datado.
Grava benchmarks/esgts/engine_peak.csv.
"""
from __future__ import annotations

import csv
import sys
from collections import defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dotenv import load_dotenv

load_dotenv(str(ROOT / ".env"))

from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
from horarios.adapters.outbound.optimizers.simulated_annealing import SimulatedAnnealingOptimizer
from horarios.adapters.outbound.persistence.sql.engine import make_engine, make_session_factory
from horarios.adapters.outbound.persistence.sql.problem_repository import SqlProblemRepository

p = SqlProblemRepository(make_session_factory(make_engine())).load(1)
comp_ids = {r.id for r in p.rooms if "computadores" in r.features}
virtual_ids = {r.id for r in p.rooms if r.is_virtual}

best_tt, best_soft, best_placed = None, float("inf"), -1
for seed in (1, 7, 13):
    g = GreedyConstructiveGenerator().generate(p)
    r = SimulatedAnnealingOptimizer(max_iterations=50000, seed=seed).optimize(p, g.timetable)
    placed = len(r.timetable.assignments)
    if (placed, -r.soft_penalty) > (best_placed, -best_soft):
        best_tt, best_soft, best_placed = r.timetable, r.soft_penalty, placed
    print(f"seed={seed}: placed={placed}/{len(p.events)} soft={r.soft_penalty:.1f}", flush=True)

# Pico: por (dia, passo de 30 min), quantas salas físicas / labs estão ocupadas.
STEP = 30
occ_all = defaultdict(set)   # (day, step) -> {room_id}
occ_comp = defaultdict(set)
for a in best_tt.assignments:
    if a.room_id in virtual_ids:
        continue
    d = int(a.slot.day)
    s = a.slot.start.hour * 60 + a.slot.start.minute
    e = a.slot.end.hour * 60 + a.slot.end.minute
    for m in range(s, e, STEP):
        occ_all[(d, m)].add(a.room_id)
        if a.room_id in comp_ids:
            occ_comp[(d, m)].add(a.room_id)

peak_all = max((len(v) for v in occ_all.values()), default=0)
peak_comp = max((len(v) for v in occ_comp.values()), default=0)
n_phys = len([r for r in p.rooms if not r.is_virtual])
print(f"\nMELHOR solução: placed={best_placed}/{len(p.events)} soft={best_soft:.1f}")
print(f"PICO motor: todas={peak_all}/{n_phys}  labs={peak_comp}/{len(comp_ids)}")
print(f"(manual UG: todas=17/24, labs=7/7)")

dest = ROOT / "benchmarks" / "esgts" / "engine_peak.csv"
with open(dest, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["source", "placed", "soft", "peak_all_rooms", "n_physical", "peak_labs", "n_labs"])
    w.writerow(["engine_best_50k", best_placed, round(best_soft, 1), peak_all, n_phys, peak_comp, len(comp_ids)])
print(f"gravado {dest}")
