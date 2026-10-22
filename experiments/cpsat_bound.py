"""Limite exato CP-SAT: máximo de eventos colocáveis em simultâneo sob H1–H9 (instância ESGTS).

Reutiliza os MESMOS filtros de candidato do greedy (H4 capacidade, H5 indisp. docente, H6 turno,
H7 online->sala virtual, H8 sala indisponível, H9 sábado, indisp. de curso), de modo que o limite
é válido para o mesmo modelo que o motor usa. Os conflitos H1 (docente), H2 (turma) e H3 (sala)
são codificados como "no máximo um por recurso e passo de 30 min".
Responde à questão do guia: os eventos que o motor deixa por colocar são mesmo não-colocáveis?
"""
from __future__ import annotations

import os as _os
import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(ROOT / "src"))

import sys
import time as _t

from dotenv import load_dotenv

load_dotenv(str(ROOT / ".env"))

from ortools.sat.python import cp_model

from horarios.adapters.outbound.persistence.sql.engine import make_engine, make_session_factory
from horarios.adapters.outbound.persistence.sql.problem_repository import SqlProblemRepository
from horarios.domain.model import Day, TimeSlot
from horarios.domain.services.slot_grid import DEFAULT_DAYS, add_minutes, build_start_grid
from datetime import time

TARGET_EVENT = "GE-MI3#2"  # Marketing II (o evento residual)
DAY_END = time(23, 0)
STEP = 30


def mins(t: time) -> int:
    return t.hour * 60 + t.minute


p = SqlProblemRepository(make_session_factory(make_engine())).load(1)
starts = build_start_grid(DEFAULT_DAYS, time(8, 0), time(22, 0), STEP)
virtual = next((r for r in p.rooms if r.is_virtual), None)
print(f"ESGTS: {len(p.events)} eventos | slots/grelha={len(starts)} | salas={len(p.rooms)}", flush=True)


def candidates(event):
    course = p.course_of_event(event.id)
    instr_id = p.event_instructor_id(event.id)
    instr = p.instructor(instr_id) if instr_id is not None else None
    group_ids = tuple(p.event_group_ids(event.id))
    needed = p.required_capacity(event.id)
    duration = p.event_duration(event.id)
    block_online = p.event_online(event.id)
    features = p.event_required_features(event.id)
    sw = p.shift_window(course.shift) if course.shift else None
    out = []
    for day, start in starts:
        if day == Day.SATURDAY and not course.saturday:
            continue
        end = add_minutes(start, duration)
        if end is None or end > DAY_END:
            continue
        slot = TimeSlot(day=day, start=start, end=end)
        if sw is not None and not sw.contains(slot):
            continue
        if instr is not None and any(slot.overlaps(b) for b in instr.unavailability):
            continue
        if any(slot.overlaps(b) for b in course.unavailability):
            continue
        steps = tuple(range(mins(start) // STEP, (mins(end) + STEP - 1) // STEP))
        online = block_online or p.programme_online(course.programme, day)
        if online and virtual is not None:
            out.append((day, steps, None))
        else:
            for room in p.rooms:
                if room.is_virtual or not features <= room.features:
                    continue
                if room.capacity < needed:
                    continue
                if any(slot.overlaps(b) for b in room.unavailability):
                    continue
                out.append((day, steps, room.id))
    return out, instr_id, group_ids


model = cp_model.CpModel()
t0 = _t.perf_counter()
event_vars: dict[str, list] = {}
cand_meta: dict[str, list] = {}  # (day, steps, room_id) por var, para o warm-start
res_step: dict[tuple, list] = {}
no_candidate = []
total_cands = 0
for ev in p.events:
    cands, instr_id, group_ids = candidates(ev)
    if not cands:
        no_candidate.append(ev.id)
        event_vars[ev.id] = []
        cand_meta[ev.id] = []
        continue
    xs = []
    metas = []
    for i, (day, steps, room_id) in enumerate(cands):
        x = model.NewBoolVar(f"x_{ev.id}_{i}")
        xs.append(x)
        metas.append((day, steps, room_id))
        for s in steps:
            if instr_id is not None:
                res_step.setdefault(("I", instr_id, day, s), []).append(x)
            for gid in group_ids:
                res_step.setdefault(("G", gid, day, s), []).append(x)
            if room_id is not None:
                res_step.setdefault(("R", room_id, day, s), []).append(x)
    event_vars[ev.id] = xs
    cand_meta[ev.id] = metas
    total_cands += len(xs)
    model.Add(sum(xs) <= 1)

for xs in res_step.values():
    if len(xs) > 1:
        model.AddAtMostOne(xs)

placed = model.NewIntVar(0, len(p.events), "placed")
model.Add(placed == sum(x for xs in event_vars.values() for x in xs))
model.Maximize(placed)
print(f"Modelo: {total_cands} candidatos, {len(res_step)} recursos-passo, "
      f"sem candidato={len(no_candidate)} ({no_candidate[:5]}) | build {_t.perf_counter()-t0:.1f}s",
      flush=True)

# Warm-start com a solução do greedy (coloca 407) -> CP-SAT arranca perto do ótimo.
from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator

g = GreedyConstructiveGenerator().generate(p)
hinted = 0
for a in g.timetable.assignments:
    metas = cand_meta.get(a.event_id, [])
    xs = event_vars.get(a.event_id, [])
    room_key = None if (virtual is not None and a.room_id == virtual.id) else a.room_id
    steps = tuple(range(mins(a.slot.start) // STEP, (mins(a.slot.end) + STEP - 1) // STEP))
    for x, (day, msteps, rid) in zip(xs, metas):
        if day == a.slot.day and msteps == steps and rid == room_key:
            model.AddHint(x, 1)
            hinted += 1
            break
print(f"Warm-start greedy: {hinted}/{len(g.timetable.assignments)} colocações como hint", flush=True)

solver = cp_model.CpSolver()
solver.parameters.max_time_in_seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 600.0
solver.parameters.num_search_workers = 12
solver.parameters.log_search_progress = False
status = solver.Solve(model)
names = {cp_model.OPTIMAL: "OPTIMAL", cp_model.FEASIBLE: "FEASIBLE",
         cp_model.INFEASIBLE: "INFEASIBLE", cp_model.UNKNOWN: "UNKNOWN"}
print(f"\nStatus: {names.get(status, status)}", flush=True)
print(f"Máx. colocados = {int(solver.ObjectiveValue())} / {len(p.events)} "
      f"(bound={solver.BestObjectiveBound():.0f})", flush=True)
print(f"Tempo: {solver.WallTime():.1f}s", flush=True)
tgt = event_vars.get(TARGET_EVENT, [])
tgt_placed = any(solver.Value(x) == 1 for x in tgt) if tgt else False
print(f"Evento residual {TARGET_EVENT} (Marketing II): "
      f"{'COLOCADO' if tgt_placed else 'não colocado'} | candidatos={len(tgt)}", flush=True)
