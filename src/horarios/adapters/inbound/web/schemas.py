"""DTOs da API HTTP (contrato com o frontend).

Modelos de request/response independentes do domínio: a API não expõe as entidades internas,
o que permite evoluí-las sem quebrar o frontend.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel


class InstanceSummary(BaseModel):
    rooms: int
    instructors: int
    groups: int
    courses: int
    events: int


class RunResult(BaseModel):
    placed: int
    total: int
    unplaced: int
    hard_violations: int
    soft_penalty: float


class TimetableEntry(BaseModel):
    event_id: str
    course: str
    programme: str
    year: int | None = None
    instructor: str
    groups: list[str]
    turno: int | None = None  # turno do evento (None = comum/ano inteiro)
    day: str
    day_index: int
    start: str
    end: str
    room: str
    online: bool


class SoftItem(BaseModel):
    constraint_id: str
    description: str
    penalty: float
    count: int


class UnplacedItem(BaseModel):
    course: str
    reason: str
    detail: str
    suggestion: str


class HardItem(BaseModel):
    constraint_id: str
    description: str
    count: int
    samples: list[str]


class DiagnosisDTO(BaseModel):
    viable: bool
    hard_violations: int
    placed: int
    total: int
    soft_total: float
    soft_breakdown: list[SoftItem]
    unplaced: list[UnplacedItem]
    hard_breakdown: list[HardItem] = []


class ImportRequest(BaseModel):
    path: str | None = None


class OptimizeRequest(BaseModel):
    iterations: int = 6000


class AskRequest(BaseModel):
    question: str


class AskResponse(BaseModel):
    answer: str


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class MeResponse(BaseModel):
    username: str
    role: str


# --- Gestão de instâncias (problemas) e CRUD de entidades ---


class ProblemDTO(BaseModel):
    id: int
    name: str


class ProblemImportRequest(BaseModel):
    name: str
    path: str | None = None


class RoomDTO(BaseModel):
    id: int
    code: str
    name: str
    capacity: int
    features: list[str]
    is_virtual: bool


class RoomWrite(BaseModel):
    code: str
    name: str
    capacity: int
    features: list[str] = []
    is_virtual: bool = False


class InstructorDTO(BaseModel):
    id: int
    code: str
    name: str
    active: bool = True
    category: str | None = None


class InstructorWrite(BaseModel):
    code: str
    name: str
    active: bool = True
    category: str | None = None


class GroupDTO(BaseModel):
    id: int
    code: str
    name: str
    programme: str | None
    year: int | None
    turno: str | None
    size: int


class GroupWrite(BaseModel):
    code: str
    name: str
    size: int
    programme: str | None = None
    year: int | None = None
    turno: str | None = None


class CourseDTO(BaseModel):
    id: int
    code: str
    name: str
    programme: str | None
    year: int | None
    instructor_code: str | None
    group_codes: list[str]
    weekly_minutes: int
    total_minutes: int  # carga total do período = semanal × semanas letivas
    semanas_letivas: int
    enrollment: int | None
    online: bool
    per_turno: bool
    required_features: list[str]


class CourseWrite(BaseModel):
    code: str
    name: str
    weekly_minutes: int = 60
    total_minutes: int | None = None  # se dado, define a carga semanal (= total ÷ semanas letivas)
    enrollment: int | None = None
    online: bool = False
    per_turno: bool = False
    programme: str | None = None
    year: int | None = None
    instructor_code: str | None = None
    group_codes: list[str] = []
    required_features: list[str] = []


# --- Blocos por tipologia (T/TP/P/PL) e configuração da instância ---


class BlockDTO(BaseModel):
    id: int
    kind: str
    instructor_code: str | None
    online: bool
    session_minutes: list[int]
    group_codes: list[str]
    required_features: list[str]
    num_turnos: int = 1
    turno_instructors: list[str | None] = []  # docente por turno (1..num_turnos)
    period_total_minutes: int = 0  # carga total do período = semanal × semanas letivas


class BlockWrite(BaseModel):
    kind: str
    instructor_code: str | None = None
    total_minutes: int | None = None  # carga SEMANAL do bloco (empacotada em sessões)
    period_total_minutes: int | None = None  # se dado, define a semanal (= total ÷ semanas letivas)
    session_minutes: list[int] | None = None  # explícito (desdobrar); None = packing por omissão
    turno: str | None = None  # para a audiência de P/PL
    online: bool = False
    extra_features: list[str] = []
    num_turnos: int = 1  # 1 = comum; N = desdobrado em N turnos
    turno_instructors: list[str | None] = []  # docente por turno (códigos; vazio = a contratar)


class ShiftWindowDTO(BaseModel):
    shift: str
    start: str  # 'HH:MM'
    end: str


class OnlineDayDTO(BaseModel):
    programme: str
    day: int  # 1=Segunda ... 7=Domingo


class AcademicBreakDTO(BaseModel):
    label: str
    start: str  # 'YYYY-MM-DD'
    end: str


class DailyLimitDTO(BaseModel):
    programme: str
    max_minutes: int | None = None  # limite de minutos de aulas/dia; None = sem limite


class ConfigDTO(BaseModel):
    shift_windows: list[ShiftWindowDTO] = []
    online_days: list[OnlineDayDTO] = []
    semester_start: str | None = None  # 'YYYY-MM-DD'
    ignore_holidays: bool = True
    breaks: list[AcademicBreakDTO] = []
    daily_limits: list[DailyLimitDTO] = []


# --- Versões de horários (árvore de versões e cenários) ---


class VersionDTO(BaseModel):
    id: int
    problem_id: int
    parent_id: int | None
    name: str | None
    kind: str
    created_at: datetime
    hard_violations: int | None
    soft_penalty: float | None
    placed: int | None
    total_events: int | None
    observacoes: str | None = None


class SaveVersionRequest(BaseModel):
    name: str | None = None


class ObservacoesRequest(BaseModel):
    observacoes: str | None = None


class BranchRequest(BaseModel):
    name: str | None = None


class CompareSide(BaseModel):
    version: VersionDTO
    entries: list[TimetableEntry]


class CompareDTO(BaseModel):
    left: CompareSide
    right: CompareSide


# --- Edição incremental (mover/trocar/remover) e reporte de conflitos ---


class MoveRequest(BaseModel):
    event_id: str
    day: int  # 1=Segunda ... 7=Domingo
    start: str  # 'HH:MM'
    room_id: str


class SwapRequest(BaseModel):
    event_a: str
    event_b: str


class UnassignRequest(BaseModel):
    event_id: str


class ConflictDTO(BaseModel):
    constraint_id: str
    severity: str
    message: str
    involved: list[str]


class EditResult(BaseModel):
    run_result: RunResult
    conflicts: list[ConflictDTO]


# --- Cenários "e-se": alterações de disponibilidade + re-resolver ---


class ScenarioChangeWrite(BaseModel):
    kind: str  # 'room_unavailable' | 'instructor_unavailable'
    target: str  # código da sala ou do docente
    day: int  # 1=Segunda ... 7=Domingo
    start: str  # 'HH:MM'
    end: str


class ScenarioChangeDTO(BaseModel):
    id: int
    kind: str
    target: str
    day: int
    start: str
    end: str


# --- Assistente com tool-calling (o LLM propõe; o utilizador confirma) ---


class ProposedActionDTO(BaseModel):
    tool: str
    args: dict[str, Any] = {}
    description: str


class AgentReplyDTO(BaseModel):
    answer: str
    proposed_actions: list[ProposedActionDTO] = []


class AgentActRequest(BaseModel):
    tool: str
    args: dict[str, Any] = {}


# --- Cursos (entidade de configuração) + config por ano ---


class ProgrammeYearDTO(BaseModel):
    year: int
    period: str = "diurno"  # 'diurno' | 'pos_laboral'
    saturday: bool = False
    num_turnos: int = 1
    turno_size: int = 30
    semanas_letivas: int = 13  # semanas letivas do semestre deste ano


class ProgrammeDTO(BaseModel):
    id: int
    code: str
    name: str
    years: int
    year_config: list[ProgrammeYearDTO] = []


class ProgrammeWrite(BaseModel):
    code: str
    name: str
    years: int = 3
