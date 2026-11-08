"""Procura vs capacidade (RQ1) e heatmap de ocupação do horário real ESGTS.

Estático: procura (horas/semana) por categoria de sala vs capacidade (salas x janela x dias).
Heatmap: ocupação simultânea por slot de 30 min (todas as salas e labs) a partir do CSV real.
Grava benchmarks/esgts/capacity.csv e occupancy_heatmap.pdf/.png.
"""
from __future__ import annotations

import os as _os
import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(ROOT / "src"))

import csv
from collections import defaultdict

from dotenv import load_dotenv

load_dotenv(str(ROOT / ".env"))

from horarios.adapters.outbound.persistence.sql.engine import make_engine, make_session_factory
from horarios.adapters.outbound.persistence.sql.problem_repository import SqlProblemRepository
from horarios.adapters.outbound.importers.legacy_timetable import (
    _DAY_PT, as_int, clean_text, duration_minutes, is_virtual_room, normalize_room_key, parse_time,
)

CSV = _os.environ.get("ESGTS_CSV", str(_Path.home() / "Downloads" / "H_2025-26_S22026_4_11-ComMestrados(HorariosPExcel).csv"))
WINDOW_H = 15.0        # 08:00-23:00
WEEKDAYS = 5           # seg-sex (sábado tratado à parte)
COMP = {"SI2", "SI3", "SI4", "SI5", "SI6", "LABM", "LABR"}

p = SqlProblemRepository(make_session_factory(make_engine())).load(1)

# --- Estático: procura por feature + online ---
comp_h = sum(p.event_duration(e.id) for e in p.events if p.event_required_features(e.id)) / 60
nofeat_h = sum(p.event_duration(e.id) for e in p.events if not p.event_required_features(e.id)) / 60
online_n = sum(1 for e in p.events if p.event_online(e.id))
online_h = sum(p.event_duration(e.id) for e in p.events if p.event_online(e.id)) / 60
# Horas online desagregadas por feature, para as descontar APENAS das linhas físicas: as sessões
# sempre-online usam a sala virtual e nunca competem por sala física (não devem inflar a utilização).
online_comp_h = sum(
    p.event_duration(e.id) for e in p.events if p.event_online(e.id) and p.event_required_features(e.id)
) / 60
online_nofeat_h = online_h - online_comp_h
total_h = comp_h + nofeat_h
# Procura FÍSICA (exclui o que é servido pela sala virtual).
comp_phys_h = comp_h - online_comp_h
nofeat_phys_h = nofeat_h - online_nofeat_h
total_phys_h = total_h - online_h

cats = {
    "Computer labs": [r for r in p.rooms if "computadores" in r.features],
    "Specialised (AZB/VFX)": [r for r in p.rooms if not r.features and not r.is_virtual and (r.id.startswith("AZB") or r.id.startswith("VFX"))],
    "Standard classrooms": [r for r in p.rooms if not r.features and not r.is_virtual and not (r.id.startswith("AZB") or r.id.startswith("VFX"))],
}
print("=== Procura (física) vs capacidade (janela 15h x 5 dias úteis) ===")
rows = []
for name, rr in cats.items():
    avail = len(rr) * WINDOW_H * WEEKDAYS
    demand = comp_phys_h if name == "Computer labs" else (nofeat_phys_h if name == "Standard classrooms" else 0.0)
    util = demand / avail * 100 if avail else 0
    print(f"  {name:22} salas={len(rr):2} cap={avail:7.0f}h  procura={demand:7.1f}h  util={util:5.1f}%")
    rows.append([name, len(rr), round(avail), round(demand, 1), round(util, 1)])
phys = [r for r in p.rooms if not r.is_virtual]
avail_all = len(phys) * WINDOW_H * WEEKDAYS
print(f"  {'TODAS as salas físicas':22} salas={len(phys):2} cap={avail_all:7.0f}h  procura={total_phys_h:7.1f}h  util={total_phys_h/avail_all*100:5.1f}%")
print(f"  Teams (virtual): online={online_n} eventos, {online_h:.1f} h/semana (excluídas das linhas físicas)")
rows.append(["All physical", len(phys), round(avail_all), round(total_phys_h, 1), round(total_phys_h / avail_all * 100, 1)])
rows.append(["Virtual (Teams)", 1, "", round(online_h, 1), ""])

with open(str(ROOT / "benchmarks/esgts/capacity.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["category", "rooms", "available_h_week", "demand_h_week", "utilisation_pct"])
    w.writerows(rows)

# --- Heatmap de ocupação (horário real, linhas com dia válido) ---
STEP = 30
n_steps = int(WINDOW_H * 60 // STEP)  # 30 passos de 30 min (08:00-23:00)
occ_all = [[0] * 6 for _ in range(n_steps)]   # [step][day0..5]  dias 2..7 -> col 0..5
occ_comp = [[0] * 6 for _ in range(n_steps)]
for r in list(csv.reader(open(CSV, encoding="cp1252")))[1:]:
    if not any(clean_text(c) for c in r):
        continue
    dia = as_int(r[0])
    if dia not in _DAY_PT:
        continue
    curso = clean_text(r[4]) if len(r) > 4 else ""
    if curso and curso[:1] in ("M", "m"):
        continue  # mestrado (datado) -> excluído do heatmap semanal
    s = parse_time(r[1]); e = parse_time(r[2])
    sala = clean_text(r[6]) if len(r) > 6 else None
    if s is None or e is None or not sala:
        continue
    dur = duration_minutes(s, e)
    if not (1 <= dur <= 360):
        continue
    rk = normalize_room_key(sala)
    if is_virtual_room(rk):
        continue
    sm = s.hour * 60 + s.minute
    for st_i in range(max(0, (sm - 480) // STEP), min(n_steps, (sm - 480 + dur + STEP - 1) // STEP)):
        occ_all[st_i][dia - 2] += 1
        if rk in COMP:
            occ_comp[st_i][dia - 2] += 1

peak_all = max(max(row) for row in occ_all)
peak_comp = max(max(row) for row in occ_comp)
print(f"\n=== Ocupação (horário real) ===")
print(f"pico simultâneo: todas={peak_all} salas (de {len(phys)}); labs={peak_comp} (de 7)")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
ylabels = [f"{8 + (i * STEP) // 60:02d}:{(i * STEP) % 60:02d}" for i in range(n_steps)]
fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 5.2))
for ax, occ, title, nroom in [(a1, occ_all, "All rooms", len(phys)), (a2, occ_comp, "Computer labs", 7)]:
    im = ax.imshow([[c / nroom for c in row] for row in occ], aspect="auto", cmap="YlOrRd", vmin=0, vmax=1)
    ax.set_xticks(range(6)); ax.set_xticklabels(days, fontsize=8)
    ax.set_yticks(range(0, n_steps, 2)); ax.set_yticklabels(ylabels[::2], fontsize=7)
    ax.set_title(title, fontsize=10)
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04, label="occupied fraction")
fig.tight_layout()
fig.savefig(str(ROOT / "benchmarks/esgts/occupancy_heatmap.pdf"))
fig.savefig(str(ROOT / "benchmarks/esgts/occupancy_heatmap.png"), dpi=140)
print("figura: benchmarks/esgts/occupancy_heatmap.pdf (+.png)")
