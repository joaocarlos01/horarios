"""Estado e orquestração da API web (composition root do adapter).

Mantém, em memória, a instância (``Problem``) e o horário (``Timetable``) atuais, e compõe os
adapters concretos (importador Excel, gerador greedy, Simulated Annealing, explicabilidade,
assistente). A persistência em BD entrará depois como novo adapter, sem alterar isto.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import HTTPException

from horarios.adapters.inbound.web.schemas import (
    DiagnosisDTO,
    InstanceSummary,
    RunResult,
    SoftItem,
    TimetableEntry,
    UnplacedItem,
)
from horarios.adapters.outbound.importers.template_importer import ExcelTemplateImporter
from horarios.adapters.outbound.llm.template_verbalizer import TemplateVerbalizer
from horarios.adapters.outbound.optimizers.greedy import GreedyConstructiveGenerator
from horarios.adapters.outbound.optimizers.simulated_annealing import SimulatedAnnealingOptimizer
from horarios.application.use_cases.assistant import Assistant
from horarios.domain.model import Problem, Timetable
from horarios.domain.services.evaluation import hard_violations, soft_penalty
from horarios.domain.services.explanation import diagnose

DEFAULT_TEMPLATE = Path("data/samples/horarios_input_template.xlsx")


class SchedulingSession:
    """Sessão de trabalho: instância e horário atuais, em memória."""

    def __init__(self) -> None:
        self._problem: Problem | None = None
        self._timetable: Timetable | None = None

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
        self._timetable = None

    def set_problem(self, problem: Problem) -> None:
        """Define a instância ativa (ex.: carregada da BD) e limpa o horário."""
        self._problem = problem
        self._timetable = None

    def generate(self) -> None:
        self._timetable = GreedyConstructiveGenerator().generate(self.problem).timetable

    def optimize(self, iterations: int) -> None:
        initial = GreedyConstructiveGenerator().generate(self.problem)
        result = SimulatedAnnealingOptimizer(max_iterations=iterations).optimize(
            self.problem, initial.timetable
        )
        self._timetable = result.timetable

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
        p = self.problem
        entries: list[TimetableEntry] = []
        for a in self.timetable.assignments:
            course = p.course_of_event(a.event_id)
            entries.append(
                TimetableEntry(
                    event_id=a.event_id,
                    course=course.name,
                    instructor=p.instructor(course.instructor_id).name,
                    groups=[p.group(gid).name for gid in course.group_ids],
                    day=a.slot.day.pt_label,
                    day_index=int(a.slot.day),
                    start=a.slot.start.strftime("%H:%M"),
                    end=a.slot.end.strftime("%H:%M"),
                    room=p.room(a.room_id).name,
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
        )

    def ask(self, question: str) -> str:
        assistant = Assistant(self.problem, self.timetable, TemplateVerbalizer())
        return assistant.ask(question)
