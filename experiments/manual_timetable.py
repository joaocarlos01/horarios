"""Avaliação do horário MANUAL da ESGTS a partir do CSV institucional.

Só as linhas com dia válido (2-7) entram (as sem dia são mestrados datados, formato não semanal).
Conta conflitos FÍSICOS sob as mesmas definições de sobreposição do evaluation.py:
  H1 = mesmo docente sobreposto no tempo; H3 = mesma sala física sobreposta;
  H2 = mesma turma (curso+ano+turno; teórica sem turno abrange todos os turnos) sobreposta.
H5 (indisponibilidade) é SIMULADA no modelo -> não comparável. H4 (capacidade) é estimada -> ressalva.
Grava benchmarks/esgts/manual_timetable.csv.
"""
from __future__ import annotations

import os as _os
import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(ROOT / "src"))

import csv
import sys
from collections import defaultdict
from itertools import combinations

from horarios.adapters.outbound.importers.legacy_timetable import (
    _DAY_PT,
    as_int,
    clean_text,
    duration_minutes,
    is_virtual_room,
    normalize_room_key,
    parse_time,
)

CSV = _os.environ.get("ESGTS_CSV", str(_Path.home() / "Downloads" / "H_2025-26_S22026_4_11-ComMestrados(HorariosPExcel).csv"))


def is_master(prog: str) -> bool:
    return prog[:1] in ("M", "m") and prog not in ()  # MCF, MGOES, MGUS, MIA, Mgest


rows = list(csv.reader(open(CSV, encoding="cp1252")))[1:]
recs = []  # (day, s, e, room_key|None, instr, prog, year, turno, master)
skipped_no_day = 0
for r in rows:
    if not any(clean_text(c) for c in r):
        continue
    dia = as_int(r[0])
    disc = clean_text(r[3]) if len(r) > 3 else None
    curso = clean_text(r[4]) if len(r) > 4 else None
    ano = as_int(r[5]) if len(r) > 5 else None
    sala = clean_text(r[6]) if len(r) > 6 else None
    turno = clean_text(r[7]) if len(r) > 7 else None
    doc = clean_text(r[8]) if len(r) > 8 else None
    if dia not in _DAY_PT:
        skipped_no_day += 1
        continue
    if not disc or not curso or not doc:
        continue
    s = parse_time(r[1]); e = parse_time(r[2])
    if s is None or e is None:
        continue
    dur = duration_minutes(s, e)
    if not (1 <= dur <= 360):
        continue
    sm = s.hour * 60 + s.minute
    em = sm + dur
    rk = normalize_room_key(sala) if sala else None
    if rk and is_virtual_room(rk):
        rk = None  # sala virtual (Teams) não gera conflito de sala
    recs.append((dia, sm, em, rk, doc, curso, ano, turno, is_master(curso)))

print(f"Linhas com dia válido no horário manual: {len(recs)} | ignoradas sem dia válido: {skipped_no_day}")
print(f"Das {len(recs)}: {sum(1 for x in recs if x[8])} de mestrado (M*), {sum(1 for x in recs if not x[8])} de licenciatura")


def overlap(a, b) -> bool:
    return a[0] == b[0] and a[1] < b[2] and b[1] < a[2]  # mesmo dia, intervalos cruzam


def count_pairs(key_fn, label):
    buckets = defaultdict(list)
    for rec in recs:
        k = key_fn(rec)
        if k is not None:
            buckets[k].append(rec)
    clashes = 0
    master_involved = 0
    for k, group in buckets.items():
        for a, b in combinations(group, 2):
            if overlap(a, b):
                clashes += 1
                if a[8] or b[8]:
                    master_involved += 1
    print(f"{label}: {clashes} conflitos ({master_involved} envolvem mestrado)")
    return clashes, master_involved


print()
h1 = count_pairs(lambda r: r[4], "H1 docente sobreposto")
h3 = count_pairs(lambda r: r[3], "H3 sala sobreposta")  # rk None (virtual/sem sala) excluído


# H2: turma. Bucket por (curso, ano). Dentro, teórica (turno None) cruza com tudo;
# práticas só cruzam dentro do mesmo turno.
def h2_count():
    buckets = defaultdict(list)
    for rec in recs:
        buckets[(rec[5], rec[6])].append(rec)
    clashes = 0
    mi = 0
    for k, group in buckets.items():
        for a, b in combinations(group, 2):
            if not overlap(a, b):
                continue
            ta, tb = a[7], b[7]
            same_turno = (ta is None) or (tb is None) or (ta == tb)
            if same_turno:
                clashes += 1
                if a[8] or b[8]:
                    mi += 1
    print(f"H2 turma sobreposta: {clashes} conflitos ({mi} envolvem mestrado)")
    return clashes, mi


h2 = h2_count()

with open(str(ROOT / "benchmarks/esgts/manual_timetable.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["constraint", "violations", "of_which_master"])
    w.writerow(["H1_instructor", h1[0], h1[1]])
    w.writerow(["H2_group", h2[0], h2[1]])
    w.writerow(["H3_room", h3[0], h3[1]])
    w.writerow(["rows_evaluated", len(recs), sum(1 for x in recs if x[8])])
print("\nGravado benchmarks/esgts/manual_timetable.csv")
