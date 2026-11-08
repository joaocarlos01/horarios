"""Classifica os conflitos SÓ-LICENCIATURA do horário manual por causa (temporário)."""
from __future__ import annotations

import csv
import os
import sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from horarios.adapters.outbound.importers.legacy_timetable import (
    _DAY_PT, as_int, clean_text, duration_minutes, is_virtual_room, normalize_room_key, parse_time,
)

CSV = os.environ.get("ESGTS_CSV", str(Path.home() / "Downloads" / "H_2025-26_S22026_4_11-ComMestrados(HorariosPExcel).csv"))
rows = list(csv.reader(open(CSV, encoding="cp1252")))[1:]
recs = []  # (day, s, e, room, instr, prog, year, turno, disc, master)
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
    if dia not in _DAY_PT or not disc or not curso or not doc:
        continue
    s = parse_time(r[1]); e = parse_time(r[2])
    if s is None or e is None:
        continue
    dur = duration_minutes(s, e)
    if not (1 <= dur <= 360):
        continue
    sm = s.hour * 60 + s.minute
    rk = normalize_room_key(sala) if sala else None
    if rk and is_virtual_room(rk):
        rk = None
    recs.append((dia, sm, sm + dur, rk, doc, curso, ano, turno, disc, curso[:1] in ("M", "m")))


def overlap(a, b):
    return a[0] == b[0] and a[1] < b[2] and b[1] < a[2]


def classify(key_fn, label, extra=None):
    buckets = defaultdict(list)
    for rec in recs:
        if rec[9]:  # excluir mestrado -> só UG
            continue
        k = key_fn(rec)
        if k is not None:
            buckets[k].append(rec)
    cats = Counter()
    pairs = []
    for group in buckets.values():
        for a, b in combinations(group, 2):
            if not overlap(a, b):
                continue
            if extra and not extra(a, b):
                continue
            same_disc = a[8] == b[8]
            same_room = a[3] is not None and a[3] == b[3]
            same_doc = a[4] == b[4]
            if same_disc:
                cat = "same discipline (duplicate/co-taught/split record)"
            else:
                cat = "different disciplines (candidate real clash)"
            cats[cat] += 1
            if not same_disc:
                pairs.append((a[8], b[8], a[5], a[6], a[4], a[3]))
    print(f"\n{label}: {sum(cats.values())} UG-only")
    for c, n in cats.most_common():
        print(f"   {n:3}  {c}")
    for pr in pairs[:8]:
        print(f"     ex (diff-disc): {pr[2]}{pr[3]} {pr[4]!r} sala={pr[5]} :: {pr[0]!r} x {pr[1]!r}")
    same = cats["same discipline (duplicate/co-taught/split record)"]
    diff = cats["different disciplines (candidate real clash)"]
    return (label, same, diff, same + diff)


def h2_extra(a, b):
    ta, tb = a[7], b[7]
    return (ta is None) or (tb is None) or (ta == tb)


results = [
    classify(lambda r: r[4], "H1 instructor"),
    classify(lambda r: r[3], "H3 room"),
    classify(lambda r: (r[5], r[6]), "H2 cohort", extra=h2_extra),
]

dest = ROOT / "benchmarks" / "esgts" / "ug_conflicts.csv"
with open(dest, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["constraint", "same_discipline", "different_disciplines", "total_ug"])
    w.writerows(results)
print(f"\ngravado {dest}")
