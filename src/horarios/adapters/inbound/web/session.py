"""Estado e orquestração da API web (composition root do adapter).

Mantém, em memória, a instância (``Problem``) e o horário (``Timetable``) atuais, e compõe os
adapters concretos (importador Excel, gerador greedy, Simulated Annealing, explicabilidade,
assistente). A persistência em BD entrará depois como novo adapter, sem alterar isto.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from horarios.adapters.inbound.web.schemas import (
    AgentReplyDTO,
    CompareDTO,
    CompareSide,
    ConflictDTO,
    DiagnosisDTO,
    EditResult,
    HardItem,
    InstanceSummary,
    RunResult,
    ScenarioChangeDTO,
    ScenarioChangeWrite,
    SoftItem,
    TimetableEntry,
    UnplacedItem,
    VersionDTO,
)
from horarios.adapters.outbound.importers.template_importer import ExcelTemplateImporter
from horarios.adapters.outbound.llm.factory import make_verbalizer
from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
from horarios.adapters.outbound.optimizers.simulated_annealing import SimulatedAnnealingOptimizer
from horarios.application.ports.outbound.timetable_repository import (
    StoredChange,
    TimetableRepository,
    VersionMeta,
)
from horarios.application.use_cases.assistant import Assistant
from horarios.domain.model import Assignment, Day, Problem, TimeSlot, Timetable
from horarios.domain.services.evaluation import hard_violations, soft_penalty, soft_violations
from horarios.domain.services.explanation import diagnose
from horarios.domain.services.scenario import (
    INSTRUCTOR_UNAVAILABLE,
    ROOM_UNAVAILABLE,
    ScenarioChange,
    apply_scenario_changes,
)

DEFAULT_TEMPLATE = Path("data/samples/horarios_input_template.xlsx")


class SchedulingSession:
    """Sessão de trabalho: instância e horário atuais, em memória.

    Regista também o id da instância ativa e como o horário de trabalho foi produzido
    (``kind``), para o gravar como versão na árvore. A persistência de versões é um port
    injetado (``timetable_repo``).
    """

    def __init__(self, timetable_repo: TimetableRepository | None = None) -> None:
        self._problem: Problem | None = None
        self._timetable: Timetable | None = None
        self._problem_id: int | None = None
        self._kind: str = "generated"
        self._active_version_id: int | None = None
        self._timetable_repo = timetable_repo

    @property
    def problem(self) -> Problem:
        if self._problem is None:
            raise HTTPException(status_code=409, detail="Importe primeiro uma instância.")
        return self._problem

    @property
    def timetable(self) -> Timetable:
        if self._timetable is None:
            raise HTTPException(status_code=409, detail="Gere primeiro um horário.")
        return self._timetable

    def import_problem(self, path: Path) -> None:
        if not path.exists():
            raise HTTPException(status_code=404, detail=f"Ficheiro não encontrado: {path}")
        try:
            self._problem = ExcelTemplateImporter().import_problem(path)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        self._problem_id = None  # importação em memória não está persistida
        self._timetable = None

    def set_problem(self, problem: Problem, problem_id: int | None = None) -> None:
        """Define a instância ativa (ex.: carregada da BD) e limpa o horário."""
        self._problem = problem
        self._problem_id = problem_id
        self._timetable = None

    def generate(self) -> None:
        self._timetable = GreedyConstructiveGenerator().generate(self.problem).timetable
        self._kind = "generated"
        self._active_version_id = None

    def optimize(self, iterations: int) -> None:
        initial = GreedyConstructiveGenerator().generate(self.problem)
        result = SimulatedAnnealingOptimizer(max_iterations=iterations).optimize(
            self.problem, initial.timetable
        )
        self._timetable = result.timetable
        self._kind = "optimized"
        self._active_version_id = None

    def instance_summary(self) -> InstanceSummary:
        p = self.problem
        return InstanceSummary(
            rooms=len(p.rooms),
            instructors=len(p.instructors),
            groups=len(p.groups),
            courses=len(p.courses),
            events=len(p.events),
        )

    def run_result(self) -> RunResult:
        tt = self.timetable
        return RunResult(
            placed=len(tt),
            total=len(self.problem.events),
            unplaced=len(self.problem.events) - len(tt),
            hard_violations=len(hard_violations(tt, self.problem)),
            soft_penalty=round(soft_penalty(tt, self.problem), 1),
        )

    def timetable_entries(self) -> list[TimetableEntry]:
        return self._entries_for(self.timetable)

    def _entries_for(self, timetable: Timetable) -> list[TimetableEntry]:
        p = self.problem
        entries: list[TimetableEntry] = []
        for a in timetable.assignments:
            try:
                course = p.course_of_event(a.event_id)
                room = p.room(a.room_id).name
                iid = p.event_instructor_id(a.event_id)
                instructor = p.instructor(iid).name if iid is not None else "A contratar"
                # Audiência do EVENTO (não da disciplina): coorte(s) legível(eis) + turno.
                turnos_in: set[int] = set()
                groups = []
                seen: set[str] = set()
                for gid in p.event_group_ids(a.event_id):
                    base, sep, tnum = gid.partition("§")
                    if sep and tnum.isdigit():
                        turnos_in.add(int(tnum))
                    if base not in seen:
                        seen.add(base)
                        groups.append(p.group(base).name)
                turno = turnos_in.pop() if len(turnos_in) == 1 else None
            except KeyError:
                continue  # evento/recurso já não existe na instância atual
            entries.append(
                TimetableEntry(
                    event_id=a.event_id,
                    course=course.name,
                    programme=course.programme,
                    year=course.year,
                    instructor=instructor,
                    groups=groups,
                    turno=turno,
                    day=a.slot.day.pt_label,
                    day_index=int(a.slot.day),
                    start=a.slot.start.strftime("%H:%M"),
                    end=a.slot.end.strftime("%H:%M"),
                    room=room,
                    online=course.online,
                )
            )
        entries.sort(key=lambda e: (e.day_index, e.start))
        return entries

    def diagnosis_dto(self) -> DiagnosisDTO:
        report = diagnose(self.problem, self.timetable)
        return DiagnosisDTO(
            viable=report.hard_violations == 0,
            hard_violations=report.hard_violations,
            placed=report.placed,
            total=report.total_events,
            soft_total=round(report.soft_total, 1),
            soft_breakdown=[
                SoftItem(
                    constraint_id=b.constraint_id,
                    description=b.description,
                    penalty=round(b.penalty, 1),
                    count=b.count,
                )
                for b in report.soft_breakdown
            ],
            unplaced=[
                UnplacedItem(
                    course=u.course_name,
                    reason=u.reason,
                    detail=u.detail,
                    suggestion=u.suggestion,
                )
                for u in report.unplaced_reasons
            ],
            hard_breakdown=[
                HardItem(
                    constraint_id=h.constraint_id,
                    description=h.description,
                    count=h.count,
                    samples=list(h.samples),
                )
                for h in report.hard_breakdown
            ],
        )

    # --- Versões (árvore de versões e cenários) ---

    def save_version(self, name: str | None) -> VersionDTO:
        """Grava o horário de trabalho atual como uma nova versão."""
        repo = self._require_repo()
        pid = self._require_problem_id()
        tt = self.timetable
        hv, sp, placed, total = self._metrics(tt)
        parent = self._active_version_id if self._kind == "edit" else None
        vid = repo.save(
            pid, tt, name=name, kind=self._kind, parent_id=parent,
            hard_violations=hv, soft_penalty=sp, placed=placed, total_events=total,
        )
        self._active_version_id = vid
        return self._version_dto(repo.get_meta(vid))

    def list_versions(self) -> list[VersionDTO]:
        repo = self._require_repo()
        pid = self._require_problem_id()
        return [self._version_dto(m) for m in repo.list_versions(pid)]

    def load_version(self, version_id: int) -> RunResult:
        """Carrega uma versão como horário de trabalho ativo."""
        repo = self._require_repo()
        meta = self._checked_meta(repo, version_id)
        self._timetable = repo.load(version_id)
        self._kind = meta.kind
        self._active_version_id = version_id
        return self.run_result()

    def branch_version(self, version_id: int, name: str | None) -> VersionDTO:
        """Cria um filho (cópia) de uma versão — base de um cenário — e passa a trabalhá-lo."""
        repo = self._require_repo()
        pid = self._require_problem_id()
        self._checked_meta(repo, version_id)
        tt = repo.load(version_id)
        hv, sp, placed, total = self._metrics(tt)
        child = repo.save(
            pid, tt, name=name, kind="scenario", parent_id=version_id,
            hard_violations=hv, soft_penalty=sp, placed=placed, total_events=total,
        )
        self._timetable = tt
        self._kind = "scenario"
        self._active_version_id = child
        return self._version_dto(repo.get_meta(child))

    def compare_versions(self, left_id: int, right_id: int) -> CompareDTO:
        repo = self._require_repo()
        return CompareDTO(
            left=self._compare_side(repo, left_id),
            right=self._compare_side(repo, right_id),
        )

    def delete_version(self, version_id: int) -> None:
        repo = self._require_repo()
        meta = self._checked_meta(repo, version_id)
        children = [m for m in repo.list_versions(meta.problem_id) if m.parent_id == version_id]
        if children:
            raise HTTPException(
                status_code=409,
                detail="Esta versão tem ramos/cenários dependentes; apague-os primeiro.",
            )
        repo.delete(version_id)

    def _compare_side(self, repo: TimetableRepository, version_id: int) -> CompareSide:
        meta = self._checked_meta(repo, version_id)
        return CompareSide(
            version=self._version_dto(meta),
            entries=self._entries_for(repo.load(version_id)),
        )

    def _checked_meta(self, repo: TimetableRepository, version_id: int) -> VersionMeta:
        try:
            meta = repo.get_meta(version_id)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if self._problem_id is not None and meta.problem_id != self._problem_id:
            raise HTTPException(status_code=409, detail="A versão pertence a outra instância.")
        return meta

    def _metrics(self, tt: Timetable) -> tuple[int, float, int, int]:
        p = self.problem
        return (
            len(hard_violations(tt, p)),
            round(soft_penalty(tt, p), 1),
            len(tt),
            len(p.events),
        )

    def _version_dto(self, meta: VersionMeta) -> VersionDTO:
        return VersionDTO(
            id=meta.id, problem_id=meta.problem_id, parent_id=meta.parent_id,
            name=meta.name, kind=meta.kind, created_at=meta.created_at,
            hard_violations=meta.hard_violations, soft_penalty=meta.soft_penalty,
            placed=meta.placed, total_events=meta.total_events,
            observacoes=meta.observacoes,
        )

    def set_observacoes(self, version_id: int, observacoes: str | None) -> VersionDTO:
        repo = self._require_repo()
        repo.set_observacoes(version_id, observacoes)
        return self._version_dto(repo.get_meta(version_id))

    def _require_repo(self) -> TimetableRepository:
        if self._timetable_repo is None:
            raise HTTPException(status_code=500, detail="Persistência de versões indisponível.")
        return self._timetable_repo

    def _require_problem_id(self) -> int:
        if self._problem_id is None:
            raise HTTPException(
                status_code=409, detail="Selecione uma instância guardada primeiro."
            )
        return self._problem_id

    # --- Cenários "e-se" (overrides de disponibilidade + re-resolver) ---

    def list_scenario_changes(self, version_id: int) -> list[ScenarioChangeDTO]:
        repo = self._require_repo()
        self._require_scenario(repo, version_id)
        return [self._change_dto(sc) for sc in repo.list_changes(version_id)]

    def add_scenario_change(
        self, version_id: int, body: ScenarioChangeWrite
    ) -> ScenarioChangeDTO:
        repo = self._require_repo()
        self._require_scenario(repo, version_id)
        change = self._to_change(body)
        change_id = repo.add_change(version_id, change)
        return self._change_dto(StoredChange(id=change_id, change=change))

    def remove_scenario_change(self, change_id: int) -> None:
        self._require_repo().delete_change(change_id)

    def resolve_scenario(self, version_id: int, iterations: int) -> RunResult:
        """Aplica as alterações do cenário ao Problem base e re-gera; grava na versão."""
        repo = self._require_repo()
        self._require_scenario(repo, version_id)
        changes = [sc.change for sc in repo.list_changes(version_id)]
        modified = apply_scenario_changes(self.problem, changes)
        initial = GreedyConstructiveGenerator().generate(modified)
        result = SimulatedAnnealingOptimizer(max_iterations=iterations).optimize(
            modified, initial.timetable
        )
        tt = result.timetable
        hv = len(hard_violations(tt, modified))
        sp = round(soft_penalty(tt, modified), 1)
        placed, total = len(tt), len(modified.events)
        repo.replace_assignments(
            version_id, tt, hard_violations=hv, soft_penalty=sp, placed=placed, total_events=total
        )
        self._timetable = tt
        self._kind = "scenario"
        self._active_version_id = version_id
        return RunResult(
            placed=placed, total=total, unplaced=total - placed,
            hard_violations=hv, soft_penalty=sp,
        )

    def _require_scenario(self, repo: TimetableRepository, version_id: int) -> VersionMeta:
        meta = self._checked_meta(repo, version_id)
        if meta.kind != "scenario":
            raise HTTPException(
                status_code=409,
                detail="As alterações de cenário só se aplicam a ramos/cenários (ramifica primeiro).",
            )
        return meta

    def _to_change(self, body: ScenarioChangeWrite) -> ScenarioChange:
        if body.kind not in (ROOM_UNAVAILABLE, INSTRUCTOR_UNAVAILABLE):
            raise HTTPException(status_code=400, detail="Tipo de alteração inválido.")
        try:
            day = Day(body.day)
            start = time.fromisoformat(body.start)
            end = time.fromisoformat(body.end)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Dia/hora inválidos.") from exc
        if end <= start:
            raise HTTPException(status_code=400, detail="O fim tem de ser depois do início.")
        return ScenarioChange(kind=body.kind, target=body.target, day=day, start=start, end=end)

    def _change_dto(self, sc: StoredChange) -> ScenarioChangeDTO:
        return ScenarioChangeDTO(
            id=sc.id,
            kind=sc.change.kind,
            target=sc.change.target,
            day=int(sc.change.day),
            start=sc.change.start.strftime("%H:%M"),
            end=sc.change.end.strftime("%H:%M"),
        )

    # --- Edição incremental (mover/trocar/remover) ---

    def move_event(self, event_id: str, day: int, start: str, room_id: str) -> EditResult:
        """Recoloca um evento num novo dia/hora/sala; devolve os conflitos resultantes."""
        self._require_known_event(event_id)
        room_id = self._resolve_room(room_id)
        slot = self._slot_for(event_id, day, start)
        self._timetable = self.timetable.with_assignment(
            Assignment(event_id=event_id, slot=slot, room_id=room_id)
        )
        self._kind = "edit"
        return self._edit_result({event_id})

    def swap_events(self, event_a: str, event_b: str) -> EditResult:
        """Troca as colocações (slot + sala) de dois eventos já agendados."""
        tt = self.timetable
        pa, pb = tt.of_event(event_a), tt.of_event(event_b)
        if pa is None or pb is None:
            raise HTTPException(
                status_code=409, detail="Ambos os eventos têm de estar agendados para trocar."
            )
        tt = tt.with_assignment(Assignment(event_id=event_a, slot=pb.slot, room_id=pb.room_id))
        tt = tt.with_assignment(Assignment(event_id=event_b, slot=pa.slot, room_id=pa.room_id))
        self._timetable = tt
        self._kind = "edit"
        return self._edit_result({event_a, event_b})

    def unassign_event(self, event_id: str) -> EditResult:
        """Remove a colocação de um evento (fica por agendar)."""
        self._require_known_event(event_id)
        self._timetable = self.timetable.without_event(event_id)
        self._kind = "edit"
        return self._edit_result(set())

    def _slot_for(self, event_id: str, day: int, start: str) -> TimeSlot:
        try:
            day_enum = Day(day)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Dia inválido (use 1 a 7).") from exc
        try:
            start_t = time.fromisoformat(start)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Hora inválida (use HH:MM).") from exc
        minutes = self.problem.event_duration(event_id)
        end_t = (datetime.combine(date.min, start_t) + timedelta(minutes=minutes)).time()
        return TimeSlot(day=day_enum, start=start_t, end=end_t)

    def _require_known_event(self, event_id: str) -> None:
        try:
            self.problem.event(event_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Evento {event_id} não existe.") from exc

    def _resolve_room(self, room_id: str) -> str:
        """Resolve uma sala indicada por código OU nome (sem distinguir maiúsculas) no seu código.

        O ``describe_timetable`` mostra o *nome* da sala (ex.: ``Teams``), mas o código pode diferir
        (ex.: ``TEAMS``); aceitar ambos evita que o assistente ou o utilizador falhem por esse detalhe.
        """
        key = room_id.strip().casefold()
        for room in self.problem.rooms:
            if room.id.casefold() == key or room.name.casefold() == key:
                return room.id
        raise HTTPException(status_code=404, detail=f"Sala {room_id} não existe.")

    def _edit_result(self, involved: set[str]) -> EditResult:
        tt, p = self.timetable, self.problem
        violations = hard_violations(tt, p) + soft_violations(tt, p)
        conflicts = [
            ConflictDTO(
                constraint_id=v.constraint_id,
                severity=str(v.severity),
                message=v.message,
                involved=list(v.involved),
            )
            for v in violations
            if not involved or (set(v.involved) & involved)
        ]
        return EditResult(run_result=self.run_result(), conflicts=conflicts)

    def ask(self, question: str) -> str:
        assistant = Assistant(self.problem, self.timetable, make_verbalizer())
        return assistant.ask(question)

    def agent_chat(self, question: str) -> AgentReplyDTO:
        """Conversa com tool-calling: o LLM propõe ações; as de leitura correm já."""
        from horarios.adapters.inbound.web.agent import OllamaAgent
        from horarios.adapters.inbound.web.agent_tools import ToolExecutor

        fallback = Assistant(self.problem, self.timetable, make_verbalizer())
        return OllamaAgent(ToolExecutor(self), fallback).chat(question)

    def agent_act(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        """Executa uma ação de escrita já confirmada pelo utilizador."""
        from horarios.adapters.inbound.web.agent_tools import ToolExecutor

        return ToolExecutor(self).execute(tool, args)
