"""Validação da camada de explicabilidade (RQ3) na instância ESGTS.

(1) Ground-truth independente: para o evento não colocado, enumera a grelha e regista TODOS os
    bloqueadores por slot (e os slots livres), e compara a causa dominante com explain_unplaced.
(2) Latência: diagnose / explain_unplaced / explain_assignment (100 repetições).
(3) Contrafactual em ciclo fechado: aplica a relaxação proposta (reduzir a carga da turma),
    re-corre o greedy e verifica validade (evento colocado, 0 hard) e efeitos colaterais.
"""
from __future__ import annotations

import os as _os
import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(ROOT / "src"))

import statistics as st
import time as _t
from datetime import time

from dotenv import load_dotenv

load_dotenv(str(ROOT / ".env"))

from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
from horarios.adapters.outbound.persistence.sql.engine import make_engine, make_session_factory
from horarios.adapters.outbound.persistence.sql.problem_repository import SqlProblemRepository
from horarios.domain.model import Day, TimeSlot
from horarios.domain.services.evaluation import hard_violations, soft_penalty
from horarios.domain.services.explanation import (
    diagnose,
    explain_assignment,
    explain_unplaced,
)
from horarios.domain.services.slot_grid import DEFAULT_DAYS, add_minutes, build_start_grid

p = SqlProblemRepository(make_session_factory(make_engine())).load(1)
g = GreedyConstructiveGenerator().generate(p)
tt = g.timetable
print(f"greedy: placed={g.placed}/{len(p.events)} unplaced={g.unplaced}")
eid = g.unplaced[0]

# --- (1) Ground-truth independente ------------------------------------------------
starts = build_start_grid(DEFAULT_DAYS, time(8, 0), time(22, 0), 30)
course = p.course_of_event(eid)
instr_id = p.event_instructor_id(eid)
instr = p.instructor(instr_id) if instr_id is not None else None
needed = p.required_capacity(eid)
duration = p.event_duration(eid)
features = p.event_required_features(eid)
sw = p.shift_window(course.shift) if course.shift else None
has_virtual = any(r.is_virtual for r in p.rooms)

# ocupação atual
room_busy: dict[str, list] = {r.id: [] for r in p.rooms}
instr_busy: dict[str, list] = {}
group_busy: dict[str, list] = {}
for a in tt.assignments:
    room_busy.setdefault(a.room_id, []).append(a.slot)
    iid = p.event_instructor_id(a.event_id)
    if iid is not None:
        instr_busy.setdefault(iid, []).append(a.slot)
    for gid in p.event_group_ids(a.event_id):
        group_busy.setdefault(gid, []).append(a.slot)

cnt = {"instr_unavail": 0, "instr_busy": 0, "group_busy": 0, "no_room": 0, "free": 0}
n_slots = 0
for day, start in starts:
    if day == Day.SATURDAY and not course.saturday:
        continue
    end = add_minutes(start, duration)
    if end is None or end > time(23, 0):
        continue
    slot = TimeSlot(day=day, start=start, end=end)
    if sw is not None and not sw.contains(slot):
        continue
    n_slots += 1
    blockers = []
    if instr is not None and any(slot.overlaps(b) for b in instr.unavailability):
        blockers.append("instr_unavail")
    if instr_id is not None and any(slot.overlaps(b) for b in instr_busy.get(instr_id, [])):
        blockers.append("instr_busy")
    if any(slot.overlaps(b) for gid in p.event_group_ids(eid) for b in group_busy.get(gid, [])):
        blockers.append("group_busy")
    online = p.event_online(eid) or p.programme_online(course.programme, day)
    if online and has_virtual:
        has_room = True
    else:
        has_room = any(
            not r.is_virtual and features <= r.features and r.capacity >= needed
            and not any(slot.overlaps(b) for b in room_busy.get(r.id, []))
            for r in p.rooms
        )
    if not has_room:
        blockers.append("no_room")
    if not blockers:
        cnt["free"] += 1
    else:
        for b in blockers:
            cnt[b] += 1

dominant = max((k for k in cnt if k != "free"), key=lambda k: cnt[k])
xai = explain_unplaced(p, tt, eid)
reason_map = {"turma_ocupada": "group_busy", "docente_ocupado": "instr_busy",
              "docente_indisponivel": "instr_unavail", "sem_sala": "no_room", "colocavel": "free"}
print("\n--- Ground truth ---")
print(f"evento {eid} ({xai.course_name}) | slots viáveis na grelha={n_slots} | livres={cnt['free']}")
print(f"bloqueadores: {cnt}")
print(f"dominante (enumeração)={dominant} | XAI diz reason={xai.reason} -> {reason_map.get(xai.reason)}")
print(f"CONCORDA: {reason_map.get(xai.reason) == dominant}")
print(f"candidatos livres (omissão do solver vs bottleneck real): {cnt['free']} "
      f"=> {'OMISSÃO' if cnt['free'] else 'bottleneck real nesta solução parcial'}")

# --- (2) Latência -----------------------------------------------------------------
placed_eid = tt.assignments[0].event_id
def bench(fn, n=100):
    ts = []
    for _ in range(n):
        t0 = _t.perf_counter(); fn(); ts.append((_t.perf_counter() - t0) * 1000)
    ts.sort()
    return st.median(ts), ts[int(0.95 * n) - 1], max(ts)

print("\n--- Latência (ms; mediana / p95 / máx; 100 reps) ---")
for name, fn in [("diagnose", lambda: diagnose(p, tt)),
                 ("explain_unplaced", lambda: explain_unplaced(p, tt, eid)),
                 ("explain_assignment", lambda: explain_assignment(p, tt, placed_eid))]:
    med, p95, mx = bench(fn)
    print(f"{name:20} {med:7.2f} {p95:7.2f} {mx:7.2f}")

# --- (3) Contrafactual em ciclo fechado -------------------------------------------
# Relaxação proposta: reduzir a carga da turma. Operacionaliza-se removendo UMA outra
# sessão da coorte GE2 e re-correndo o greedy.
cohort = set(p.event_group_ids(eid))
victims = [e for e in p.events if e.id != eid and set(p.event_group_ids(e.id)) & cohort]
print(f"\n--- Contrafactual (reduzir carga da turma {sorted(cohort)}) ---")
print(f"eventos da coorte candidatos a remover: {len(victims)}")
base_soft = soft_penalty(tt, p)
placed_after = False
for v in victims:
    reduced = p.model_copy(update={"events": tuple(e for e in p.events if e.id != v.id)})
    gr = GreedyConstructiveGenerator().generate(reduced)
    if eid not in gr.unplaced:
        hv = len(hard_violations(gr.timetable, reduced))
        print(f"remover {v.id} ({reduced.course_of_event(eid) and ''}): {eid} COLOCADO, "
              f"hard={hv}, placed={gr.placed}/{len(reduced.events)}")
        placed_after = True
        break
if not placed_after:
    print("nenhuma remoção única da coorte colocou o evento (relaxação precisa de mais de 1 mudança)")
