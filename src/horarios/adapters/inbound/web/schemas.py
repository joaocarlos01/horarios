"""DTOs da API HTTP (contrato com o frontend).

Modelos de request/response independentes do domínio: a API não expõe as entidades internas,
o que permite evoluí-las sem quebrar o frontend.
"""

from __future__ import annotations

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
    instructor: str
    groups: list[str]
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


class DiagnosisDTO(BaseModel):
    viable: bool
    hard_violations: int
    placed: int
    total: int
    soft_total: float
    soft_breakdown: list[SoftItem]
    unplaced: list[UnplacedItem]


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


class InstructorWrite(BaseModel):
    code: str
    name: str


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
    weekly_sessions: int
    session_minutes: int
    online: bool
    required_features: list[str]


class CourseWrite(BaseModel):
    code: str
    name: str
    weekly_sessions: int = 1
    session_minutes: int = 60
    online: bool = False
    programme: str | None = None
    year: int | None = None
    instructor_code: str | None = None
    group_codes: list[str] = []
    required_features: list[str] = []
