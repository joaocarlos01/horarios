"""API HTTP (FastAPI) — adapter inbound web da Iteração 5.

Expõe o motor de horários e a gestão de dados ao frontend Next.js. É apenas mais um adapter
inbound: usa os mesmos use cases e domínio que a CLI. Endpoints de horário/dados protegidos por
JWT; o login é aberto. Instâncias e entidades persistidas em BD; horário de trabalho em memória.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session, sessionmaker

from horarios.adapters.inbound.web.data_service import ProblemDataService
from horarios.adapters.inbound.web.schemas import (
    AgentActRequest,
    AgentReplyDTO,
    AskRequest,
    AskResponse,
    BlockDTO,
    BlockWrite,
    BranchRequest,
    CompareDTO,
    ConfigDTO,
    CourseDTO,
    CourseWrite,
    DiagnosisDTO,
    EditResult,
    GroupDTO,
    GroupWrite,
    ImportRequest,
    InstanceSummary,
    InstructorDTO,
    InstructorWrite,
    LoginRequest,
    MeResponse,
    MoveRequest,
    OptimizeRequest,
    ProblemDTO,
    ProblemImportRequest,
    ProgrammeDTO,
    ProgrammeWrite,
    ProgrammeYearDTO,
    RoomDTO,
    RoomWrite,
    RunResult,
    ObservacoesRequest,
    SaveVersionRequest,
    ScenarioChangeDTO,
    ScenarioChangeWrite,
    SwapRequest,
    TimetableEntry,
    TokenResponse,
    UnassignRequest,
    VersionDTO,
)
from horarios.adapters.inbound.web.security import (
    TokenData,
    create_token,
    current_user,
    verify_password,
)
from horarios.adapters.inbound.web.session import DEFAULT_TEMPLATE, SchedulingSession
from horarios.adapters.outbound.importers.template_importer import ExcelTemplateImporter
from horarios.adapters.outbound.persistence.sql.engine import make_engine, make_session_factory
from horarios.adapters.outbound.persistence.sql.problem_repository import SqlProblemRepository
from horarios.adapters.outbound.persistence.sql.timetable_repository import SqlTimetableRepository
from horarios.adapters.outbound.persistence.sql.user_repository import SqlUserRepository
from horarios.application.ports.outbound.problem_repository import ProblemRepository
from horarios.application.ports.outbound.user_repository import UserRepository


def _session(request: Request) -> SchedulingSession:
    session: SchedulingSession = request.app.state.session
    return session


def _users(request: Request) -> UserRepository:
    return request.app.state.users  # type: ignore[no-any-return]


def _data(request: Request) -> ProblemDataService:
    return request.app.state.data  # type: ignore[no-any-return]


def _repo(request: Request) -> ProblemRepository:
    return request.app.state.problem_repo  # type: ignore[no-any-return]


SessionDep = Annotated[SchedulingSession, Depends(_session)]
UsersDep = Annotated[UserRepository, Depends(_users)]
DataDep = Annotated[ProblemDataService, Depends(_data)]
RepoDep = Annotated[ProblemRepository, Depends(_repo)]
UserDep = Annotated[TokenData, Depends(current_user)]


def create_app(session_factory: sessionmaker[Session] | None = None) -> FastAPI:
    """Cria a aplicação FastAPI. ``session_factory`` (BD) é injetável nos testes."""
    from dotenv import load_dotenv

    load_dotenv()
    app = FastAPI(title="Horários API", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    if session_factory is None:
        session_factory = make_session_factory(make_engine())
    app.state.session = SchedulingSession(SqlTimetableRepository(session_factory))
    app.state.users = SqlUserRepository(session_factory)
    app.state.data = ProblemDataService(session_factory)
    app.state.problem_repo = SqlProblemRepository(session_factory)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    _register_auth(app)
    _register_engine(app)
    _register_data(app)
    return app


def _register_auth(app: FastAPI) -> None:
    auth = APIRouter(prefix="/api/auth", tags=["auth"])

    @auth.post("/login", response_model=TokenResponse)
    def login(body: LoginRequest, users: UsersDep) -> TokenResponse:
        user = users.get_by_username(body.username)
        if user is None or not verify_password(body.password, user.password_hash):
            raise HTTPException(status_code=401, detail="Credenciais inválidas.")
        return TokenResponse(access_token=create_token(user.username, user.role))

    @auth.get("/me", response_model=MeResponse)
    def me(user: UserDep) -> MeResponse:
        return MeResponse(username=user.username, role=user.role)

    app.include_router(auth)


def _register_engine(app: FastAPI) -> None:
    api = APIRouter(prefix="/api", tags=["motor"], dependencies=[Depends(current_user)])

    @api.post("/import", response_model=InstanceSummary)
    def import_instance(body: ImportRequest, session: SessionDep) -> InstanceSummary:
        session.import_problem(Path(body.path) if body.path else DEFAULT_TEMPLATE)
        return session.instance_summary()

    @api.get("/instance", response_model=InstanceSummary)
    def instance(session: SessionDep) -> InstanceSummary:
        return session.instance_summary()

    @api.post("/generate", response_model=RunResult)
    def generate(session: SessionDep) -> RunResult:
        session.generate()
        return session.run_result()

    @api.post("/optimize", response_model=RunResult)
    def optimize(body: OptimizeRequest, session: SessionDep) -> RunResult:
        session.optimize(body.iterations)
        return session.run_result()

    @api.get("/timetable", response_model=list[TimetableEntry])
    def timetable(session: SessionDep) -> list[TimetableEntry]:
        return session.timetable_entries()

    @api.get("/diagnosis", response_model=DiagnosisDTO)
    def diagnosis(session: SessionDep) -> DiagnosisDTO:
        return session.diagnosis_dto()

    @api.post("/ask", response_model=AskResponse)
    def ask(body: AskRequest, session: SessionDep) -> AskResponse:
        return AskResponse(answer=session.ask(body.question))

    @api.post("/versions", response_model=VersionDTO)
    def save_version(body: SaveVersionRequest, session: SessionDep) -> VersionDTO:
        return session.save_version(body.name)

    @api.get("/versions", response_model=list[VersionDTO])
    def list_versions(session: SessionDep) -> list[VersionDTO]:
        return session.list_versions()

    @api.post("/versions/{version_id}/load", response_model=RunResult)
    def load_version(version_id: int, session: SessionDep) -> RunResult:
        return session.load_version(version_id)

    @api.post("/versions/{version_id}/branch", response_model=VersionDTO)
    def branch_version(version_id: int, body: BranchRequest, session: SessionDep) -> VersionDTO:
        return session.branch_version(version_id, body.name)

    @api.get("/versions/{left_id}/compare/{right_id}", response_model=CompareDTO)
    def compare_versions(left_id: int, right_id: int, session: SessionDep) -> CompareDTO:
        return session.compare_versions(left_id, right_id)

    @api.delete("/versions/{version_id}")
    def delete_version(version_id: int, session: SessionDep) -> dict[str, str]:
        session.delete_version(version_id)
        return {"status": "deleted"}

    @api.put("/versions/{version_id}/observacoes", response_model=VersionDTO)
    def set_observacoes(
        version_id: int, body: ObservacoesRequest, session: SessionDep
    ) -> VersionDTO:
        return session.set_observacoes(version_id, body.observacoes)

    @api.post("/timetable/move", response_model=EditResult)
    def move_event(body: MoveRequest, session: SessionDep) -> EditResult:
        return session.move_event(body.event_id, body.day, body.start, body.room_id)

    @api.post("/timetable/swap", response_model=EditResult)
    def swap_events(body: SwapRequest, session: SessionDep) -> EditResult:
        return session.swap_events(body.event_a, body.event_b)

    @api.post("/timetable/unassign", response_model=EditResult)
    def unassign_event(body: UnassignRequest, session: SessionDep) -> EditResult:
        return session.unassign_event(body.event_id)

    @api.get("/versions/{version_id}/changes", response_model=list[ScenarioChangeDTO])
    def list_scenario_changes(version_id: int, session: SessionDep) -> list[ScenarioChangeDTO]:
        return session.list_scenario_changes(version_id)

    @api.post("/versions/{version_id}/changes", response_model=ScenarioChangeDTO)
    def add_scenario_change(
        version_id: int, body: ScenarioChangeWrite, session: SessionDep
    ) -> ScenarioChangeDTO:
        return session.add_scenario_change(version_id, body)

    @api.delete("/scenario-changes/{change_id}")
    def delete_scenario_change(change_id: int, session: SessionDep) -> dict[str, str]:
        session.remove_scenario_change(change_id)
        return {"status": "deleted"}

    @api.post("/versions/{version_id}/resolve", response_model=RunResult)
    def resolve_scenario(
        version_id: int, body: OptimizeRequest, session: SessionDep
    ) -> RunResult:
        return session.resolve_scenario(version_id, body.iterations)

    @api.post("/agent/chat", response_model=AgentReplyDTO)
    def agent_chat(body: AskRequest, session: SessionDep) -> AgentReplyDTO:
        return session.agent_chat(body.question)

    @api.post("/agent/act")
    def agent_act(body: AgentActRequest, session: SessionDep) -> dict[str, Any]:
        return session.agent_act(body.tool, body.args)

    app.include_router(api)


def _register_data(app: FastAPI) -> None:
    data = APIRouter(prefix="/api", tags=["dados"], dependencies=[Depends(current_user)])

    @data.post("/problems/import", response_model=ProblemDTO)
    def import_to_db(
        body: ProblemImportRequest, session: SessionDep, repo: RepoDep, dsvc: DataDep
    ) -> ProblemDTO:
        path = Path(body.path) if body.path else DEFAULT_TEMPLATE
        if not path.exists():
            raise HTTPException(status_code=404, detail=f"Ficheiro não encontrado: {path}")
        try:
            problem = ExcelTemplateImporter().import_problem(path)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        problem_id = repo.save(body.name, problem)
        dsvc.ensure_programmes(problem_id)
        session.set_problem(problem, problem_id)
        return ProblemDTO(id=problem_id, name=body.name)

    @data.get("/problems", response_model=list[ProblemDTO])
    def list_problems(dsvc: DataDep) -> list[ProblemDTO]:
        return dsvc.list_problems()

    @data.post("/problems/{problem_id}/select", response_model=InstanceSummary)
    def select_problem(problem_id: int, session: SessionDep, repo: RepoDep) -> InstanceSummary:
        try:
            session.set_problem(repo.load(problem_id), problem_id)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return session.instance_summary()

    @data.delete("/problems/{problem_id}")
    def delete_problem(problem_id: int, dsvc: DataDep) -> dict[str, str]:
        dsvc.delete_problem(problem_id)
        return {"status": "deleted"}

    _register_entity_crud(data)
    app.include_router(data)


def _register_entity_crud(data: APIRouter) -> None:
    @data.get("/problems/{problem_id}/rooms", response_model=list[RoomDTO])
    def list_rooms(problem_id: int, dsvc: DataDep) -> list[RoomDTO]:
        return dsvc.list_rooms(problem_id)

    @data.post("/problems/{problem_id}/rooms", response_model=RoomDTO)
    def create_room(problem_id: int, body: RoomWrite, dsvc: DataDep) -> RoomDTO:
        return dsvc.create_room(problem_id, body)

    @data.put("/rooms/{room_id}", response_model=RoomDTO)
    def update_room(room_id: int, body: RoomWrite, dsvc: DataDep) -> RoomDTO:
        return dsvc.update_room(room_id, body)

    @data.delete("/rooms/{room_id}")
    def delete_room(room_id: int, dsvc: DataDep) -> dict[str, str]:
        dsvc.delete_room(room_id)
        return {"status": "deleted"}

    @data.get("/problems/{problem_id}/instructors", response_model=list[InstructorDTO])
    def list_instructors(problem_id: int, dsvc: DataDep) -> list[InstructorDTO]:
        return dsvc.list_instructors(problem_id)

    @data.post("/problems/{problem_id}/instructors", response_model=InstructorDTO)
    def create_instructor(problem_id: int, body: InstructorWrite, dsvc: DataDep) -> InstructorDTO:
        return dsvc.create_instructor(problem_id, body)

    @data.put("/instructors/{instructor_id}", response_model=InstructorDTO)
    def update_instructor(
        instructor_id: int, body: InstructorWrite, dsvc: DataDep
    ) -> InstructorDTO:
        return dsvc.update_instructor(instructor_id, body)

    @data.delete("/instructors/{instructor_id}")
    def delete_instructor(instructor_id: int, dsvc: DataDep) -> dict[str, str]:
        dsvc.delete_instructor(instructor_id)
        return {"status": "deleted"}

    @data.get("/problems/{problem_id}/groups", response_model=list[GroupDTO])
    def list_groups(problem_id: int, dsvc: DataDep) -> list[GroupDTO]:
        return dsvc.list_groups(problem_id)

    @data.post("/problems/{problem_id}/groups", response_model=GroupDTO)
    def create_group(problem_id: int, body: GroupWrite, dsvc: DataDep) -> GroupDTO:
        return dsvc.create_group(problem_id, body)

    @data.put("/groups/{group_id}", response_model=GroupDTO)
    def update_group(group_id: int, body: GroupWrite, dsvc: DataDep) -> GroupDTO:
        return dsvc.update_group(group_id, body)

    @data.delete("/groups/{group_id}")
    def delete_group(group_id: int, dsvc: DataDep) -> dict[str, str]:
        dsvc.delete_group(group_id)
        return {"status": "deleted"}

    @data.get("/problems/{problem_id}/courses", response_model=list[CourseDTO])
    def list_courses(problem_id: int, dsvc: DataDep) -> list[CourseDTO]:
        return dsvc.list_courses(problem_id)

    @data.post("/problems/{problem_id}/courses", response_model=CourseDTO)
    def create_course(problem_id: int, body: CourseWrite, dsvc: DataDep) -> CourseDTO:
        return dsvc.create_course(problem_id, body)

    @data.put("/courses/{course_id}", response_model=CourseDTO)
    def update_course(course_id: int, body: CourseWrite, dsvc: DataDep) -> CourseDTO:
        return dsvc.update_course(course_id, body)

    @data.delete("/courses/{course_id}")
    def delete_course(course_id: int, dsvc: DataDep) -> dict[str, str]:
        dsvc.delete_course(course_id)
        return {"status": "deleted"}

    @data.get("/courses/{course_id}/blocks", response_model=list[BlockDTO])
    def list_blocks(course_id: int, dsvc: DataDep) -> list[BlockDTO]:
        return dsvc.list_blocks(course_id)

    @data.post("/courses/{course_id}/blocks", response_model=BlockDTO)
    def create_block(course_id: int, body: BlockWrite, dsvc: DataDep) -> BlockDTO:
        return dsvc.create_block(course_id, body)

    @data.put("/blocks/{block_id}", response_model=BlockDTO)
    def update_block(block_id: int, body: BlockWrite, dsvc: DataDep) -> BlockDTO:
        return dsvc.update_block(block_id, body)

    @data.delete("/blocks/{block_id}")
    def delete_block(block_id: int, dsvc: DataDep) -> dict[str, str]:
        dsvc.delete_block(block_id)
        return {"status": "deleted"}

    @data.get("/problems/{problem_id}/config", response_model=ConfigDTO)
    def get_config(problem_id: int, dsvc: DataDep) -> ConfigDTO:
        return dsvc.get_config(problem_id)

    @data.put("/problems/{problem_id}/config", response_model=ConfigDTO)
    def set_config(problem_id: int, body: ConfigDTO, dsvc: DataDep) -> ConfigDTO:
        return dsvc.set_config(problem_id, body)

    @data.get("/problems/{problem_id}/programmes", response_model=list[ProgrammeDTO])
    def list_programmes(problem_id: int, dsvc: DataDep) -> list[ProgrammeDTO]:
        return dsvc.list_programmes(problem_id)

    @data.post("/problems/{problem_id}/programmes", response_model=ProgrammeDTO)
    def create_programme(problem_id: int, body: ProgrammeWrite, dsvc: DataDep) -> ProgrammeDTO:
        return dsvc.create_programme(problem_id, body)

    @data.put("/programmes/{programme_id}", response_model=ProgrammeDTO)
    def update_programme(programme_id: int, body: ProgrammeWrite, dsvc: DataDep) -> ProgrammeDTO:
        return dsvc.update_programme(programme_id, body)

    @data.put("/programmes/{programme_id}/years", response_model=ProgrammeDTO)
    def set_programme_years(
        programme_id: int, body: list[ProgrammeYearDTO], dsvc: DataDep
    ) -> ProgrammeDTO:
        return dsvc.set_programme_years(programme_id, body)

    @data.delete("/programmes/{programme_id}")
    def delete_programme(programme_id: int, dsvc: DataDep) -> dict[str, str]:
        dsvc.delete_programme(programme_id)
        return {"status": "deleted"}
