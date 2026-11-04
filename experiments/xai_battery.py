"""Bateria de validação da camada de explicabilidade (RQ3) — eventos bloqueados por cenários.

Motivação (correção da orientadora, Cap. 3/4): na instância ESGTS o motor coloca quase todos os
eventos, pelo que a validação da explicabilidade era um caso único. Esta bateria introduz
escassez CONTROLADA e REPRODUTÍVEL com os mecanismos que o próprio sistema oferece — indisponi-
bilidade total de docentes (H5) e redução do parque de salas (equivalente a H8) — para gerar
dezenas de eventos não colocados, e mede a explicabilidade como RESULTADO e não como caso único.

Para cada evento não colocado, em cada cenário:
  (a) a camada (``explain_unplaced``) reporta a razão-bottleneck e uma relaxação;
  (b) GROUND TRUTH independente por enumeração da grelha, com a semântica fiel do motor
      (features incluídas e ``event_group_ids``, ao contrário da camada), registando a razão
      dominante por prioridade e o nº de candidatos que não bloqueiam nada (omissões do solver);
  (c) concordância (a)=(b);
  (d) relaxação em CICLO FECHADO: aplica a relaxação sugerida, re-resolve, e verifica colocação
      com 0 violações hard, contando quantas das outras colocações mudaram (estabilidade).

Grava benchmarks/esgts/xai_battery.csv e imprime as taxas agregadas (concordância, sucesso em
ciclo fechado, nº de omissões, alterações medianas). Determinístico: greedy + SA com seed fixa.
"""
from __future__ import annotations

import csv
import statistics as st
import sys
from collections import Counter
from datetime import time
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
from horarios.domain.model import Day, Room, TimeSlot
from horarios.domain.services.evaluation import hard_violations
from horarios.domain.services.explanation import explain_unplaced
from horarios.domain.services.slot_grid import DEFAULT_DAYS, add_minutes, build_start_grid

SA_ITERS, SA_SEED = 20000, 42
ALL_DAYS = (Day.MONDAY, Day.TUESDAY, Day.WEDNESDAY, Day.THURSDAY, Day.FRIDAY, Day.SATURDAY)
FULL_WEEK = frozenset(TimeSlot(day=d, start=time(8, 0), end=time(23, 0)) for d in ALL_DAYS)
# camada.reason -> categoria do ground truth
REASON_MAP = {"turma_ocupada": "group_busy", "docente_ocupado": "instr_busy",
              "docente_indisponivel": "instr_unavail", "sem_sala": "no_room", "colocavel": "free"}


def rebuild(pr, **changes):
    """model_copy + reconstrução dos índices _by_id (model_copy do Pydantic v2 não os refaz)."""
    new = pr.model_copy(update=changes)
    new.model_post_init(None)
    return new


def block_instructors(pr, iids):
    s = set(iids)
    instrs = tuple(
        i.model_copy(update={"unavailability": FULL_WEEK}) if i.id in s else i
        for i in pr.instructors
    )
    return rebuild(pr, instructors=instrs)


def keep_rooms(pr, keep_physical):
    phys = sorted((r for r in pr.rooms if not r.is_virtual), key=lambda r: r.capacity)
    virt = [r for r in pr.rooms if r.is_virtual]
    return rebuild(pr, rooms=tuple(phys[:keep_physical] + virt))


def solve_greedy(pr):
    return GreedyConstructiveGenerator().generate(pr).timetable


def ground_truth(pr, tt, eid):
    """Enumeração fiel ao motor: razão dominante (1ª por prioridade) e nº de slots livres."""
    course = pr.course_of_event(eid)
    iid = pr.event_instructor_id(eid)
    instr = pr.instructor(iid) if iid is not None else None
    needed = pr.required_capacity(eid)
    duration = pr.event_duration(eid)
    features = pr.event_required_features(eid)
    sw = pr.shift_window(course.shift) if course.shift else None
    has_virtual = any(r.is_virtual for r in pr.rooms)
    gids = pr.event_group_ids(eid)

    room_busy: dict[str, list] = {}
    instr_busy: dict[str, list] = {}
    group_busy: dict[str, list] = {}
    for a in tt.assignments:
        if not pr.room(a.room_id).is_virtual:
            room_busy.setdefault(a.room_id, []).append(a.slot)
        aiid = pr.event_instructor_id(a.event_id)
        if aiid is not None:
            instr_busy.setdefault(aiid, []).append(a.slot)
        for gid in pr.event_group_ids(a.event_id):
            group_busy.setdefault(gid, []).append(a.slot)

    first: Counter[str] = Counter()
    free = viable = 0
    for day, start in build_start_grid(DEFAULT_DAYS, time(8, 0), time(22, 0), 30):
        if day == Day.SATURDAY and not course.saturday:
            continue
        end = add_minutes(start, duration)
        if end is None or end > time(23, 0):
            continue
        slot = TimeSlot(day=day, start=start, end=end)
        if sw is not None and not sw.contains(slot):
            continue
        viable += 1
        blockers = []
        if instr is not None and any(slot.overlaps(b) for b in instr.unavailability):
            blockers.append("instr_unavail")
        if iid is not None and any(slot.overlaps(b) for b in instr_busy.get(iid, [])):
            blockers.append("instr_busy")
        if any(slot.overlaps(b) for gid in gids for b in group_busy.get(gid, [])):
            blockers.append("group_busy")
        online = pr.event_online(eid) or pr.programme_online(course.programme, day)
        if online and has_virtual:
            has_room = True
        else:
            has_room = any(
                not r.is_virtual and features <= r.features and r.capacity >= needed
                and not any(slot.overlaps(b) for b in room_busy.get(r.id, []))
                and not any(slot.overlaps(b) for b in r.unavailability)
                for r in pr.rooms
            )
        if not has_room:
            blockers.append("no_room")
        if blockers:
            first[blockers[0]] += 1
        else:
            free += 1
    dominant = "free" if free > 0 else (first.most_common(1)[0][0] if first else "free")
    return dominant, free, viable


def relax_and_resolve(pr, tt, eid, reason):
    """Aplica a relaxação sugerida pela camada, re-resolve e mede colocação/hard/estabilidade."""
    iid = pr.event_instructor_id(eid)
    needed = pr.required_capacity(eid)
    feats = pr.event_required_features(eid)
    action = ""
    rel = pr
    use_sa = False

    if reason == "docente_indisponivel" and iid is not None:
        instrs = tuple(
            i.model_copy(update={"unavailability": frozenset()}) if i.id == iid else i
            for i in pr.instructors
        )
        rel = rebuild(pr, instructors=instrs)
        action = f"limpar indisponibilidade do docente {iid}"
    elif reason == "docente_ocupado" and iid is not None:
        victim = next((e for e in pr.events if e.id != eid and pr.event_instructor_id(e.id) == iid), None)
        if victim is not None:
            rel = rebuild(pr, events=tuple(e for e in pr.events if e.id != victim.id))
            action = f"remover outra sessao do docente {iid} ({victim.id})"
    elif reason == "turma_ocupada":
        gids = set(pr.event_group_ids(eid))
        victim = next((e for e in pr.events if e.id != eid and set(pr.event_group_ids(e.id)) & gids), None)
        if victim is not None:
            rel = rebuild(pr, events=tuple(e for e in pr.events if e.id != victim.id))
            action = f"remover outra sessao da turma ({victim.id})"
    elif reason == "sem_sala":
        extra = Room(id="RELAX_ROOM", name="Sala extra (relaxacao)", capacity=max(needed, 999), features=feats)
        rel = rebuild(pr, rooms=pr.rooms + (extra,))
        action = f"adicionar sala com capacidade >= {needed} e features exigidas"
    else:  # colocavel -> mais iteracoes (SA)
        use_sa = True
        action = f"correr SA ({SA_ITERS} iteracoes)"

    if use_sa:
        g = GreedyConstructiveGenerator().generate(rel)
        r = SimulatedAnnealingOptimizer(max_iterations=SA_ITERS, seed=SA_SEED).optimize(rel, g.timetable)
        new_tt = r.timetable
    else:
        new_tt = solve_greedy(rel)

    placed = new_tt.of_event(eid) is not None
    hard_after = len(hard_violations(new_tt, rel))
    # estabilidade: quantas colocações comuns (exceto o alvo) mudaram de (slot, sala)
    before = {a.event_id: (str(a.slot), a.room_id) for a in tt.assignments if a.event_id != eid}
    after = {a.event_id: (str(a.slot), a.room_id) for a in new_tt.assignments if a.event_id != eid}
    common = before.keys() & after.keys()
    changed = sum(1 for k in common if before[k] != after[k])
    return action, placed, hard_after, changed, len(common)


def run_scenario(name, pr):
    tt = solve_greedy(pr)
    unplaced = [e.id for e in pr.events if tt.of_event(e.id) is None]
    rows = []
    for eid in unplaced:
        ur = explain_unplaced(pr, tt, eid)
        dom, free, viable = ground_truth(pr, tt, eid)
        agree = REASON_MAP.get(ur.reason) == dom
        action, placed, hv, changed, common = relax_and_resolve(pr, tt, eid, ur.reason)
        rows.append({
            "scenario": name, "event_id": eid, "course": ur.course_name,
            "layer_reason": ur.reason, "gt_dominant": dom, "agree": int(agree),
            "gt_free_slots": free, "gt_viable_slots": viable,
            "relax_action": action, "placed_after": int(placed), "hard_after": hv,
            "assignments_changed": changed, "common_events": common,
        })
    return rows


def main():
    repo = SqlProblemRepository(make_session_factory(make_engine()))
    p = repo.load(1)

    scenarios = [
        ("H5-docentes (D097,D067 indisponiveis)", block_instructors(p, ("D097", "D067"))),
        ("Salas (manter 20 fisicas)", keep_rooms(p, 20)),
    ]
    all_rows = []
    for name, pr in scenarios:
        rows = run_scenario(name, pr)
        all_rows.extend(rows)
        print(f"\n### {name}: {len(rows)} eventos bloqueados")
        for r in rows:
            flag = "OK " if r["agree"] else "DIF"
            pl = "colocado" if r["placed_after"] else "NAO colocado"
            print(f"  [{flag}] {r['event_id']:8} camada={r['layer_reason']:20} gt={r['gt_dominant']:12} "
                  f"free={r['gt_free_slots']:2} | relax: {pl} hard={r['hard_after']} muda={r['assignments_changed']}")

    dest = ROOT / "benchmarks" / "esgts" / "xai_battery.csv"
    with open(dest, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(all_rows[0].keys()))
        w.writeheader()
        w.writerows(all_rows)

    n = len(all_rows)
    agree = sum(r["agree"] for r in all_rows)
    placed = sum(r["placed_after"] for r in all_rows)
    hardok = sum(1 for r in all_rows if r["placed_after"] and r["hard_after"] == 0)
    omissions = sum(1 for r in all_rows if r["gt_free_slots"] > 0)
    changed = [r["assignments_changed"] for r in all_rows if r["placed_after"]]
    by_cause = Counter(r["layer_reason"] for r in all_rows)
    agree_by_cause = Counter(r["layer_reason"] for r in all_rows if r["agree"])

    print("\n" + "=" * 64)
    print(f"BATERIA XAI — {n} eventos bloqueados em {len(scenarios)} cenarios")
    print(f"Concordancia camada vs ground truth : {agree}/{n} = {agree/n:.1%}")
    for c in by_cause:
        print(f"    {c:20} {agree_by_cause[c]}/{by_cause[c]}")
    print(f"Relaxacao em ciclo fechado (colocado): {placed}/{n} = {placed/n:.1%}")
    print(f"   ... com 0 violacoes hard          : {hardok}/{n} = {hardok/n:.1%}")
    print(f"Omissoes do solver (free>0)          : {omissions}/{n}")
    if changed:
        print(f"Colocacoes alteradas pela relaxacao   : mediana={st.median(changed):.0f} "
              f"min={min(changed)} max={max(changed)}")
    print(f"CSV: {dest}")


if __name__ == "__main__":
    main()
