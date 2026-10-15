"""Serviço de dados da API: CRUD das entidades de um problema (edição live).

Opera diretamente sobre o ORM e devolve DTOs. Usado pela página de Configuração para importar,
listar e editar salas, docentes, turmas e disciplinas, persistindo em BD.
"""

from __future__ import annotations

from datetime import date, time

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from horarios.adapters.inbound.web.schemas import (
    AcademicBreakDTO,
    BlockDTO,
    BlockWrite,
    ConfigDTO,
    DailyLimitDTO,
    CourseDTO,
    CourseWrite,
    GroupDTO,
    GroupWrite,
    InstructorDTO,
    InstructorWrite,
    OnlineDayDTO,
    ProblemDTO,
    ProgrammeDTO,
    ProgrammeWrite,
    ProgrammeYearDTO,
    RoomDTO,
    RoomWrite,
    ShiftWindowDTO,
)
from horarios.adapters.outbound.persistence.sql import models
from horarios.domain.model import TeachingBlock
from horarios.domain.services.block_builder import build_block


def _split(value: str) -> list[str]:
    return [p.strip() for p in value.split(";") if p.strip()]


def _join(values: list[str]) -> str:
    return ";".join(v.strip() for v in values if v.strip())


class ProblemDataService:
    """CRUD das entidades de um problema, sobre a base de dados."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    # --- Problemas ---
    def list_problems(self) -> list[ProblemDTO]:
        with self._session_factory() as session:
            rows = session.scalars(select(models.Problem)).all()
            return [ProblemDTO(id=p.id, name=p.name) for p in rows]

    def delete_problem(self, problem_id: int) -> None:
        with self._session_factory() as session:
            prob = session.get(models.Problem, problem_id)
            if prob is None:
                raise HTTPException(status_code=404, detail="Problema não encontrado.")
            session.delete(prob)
            session.commit()

    # --- Salas ---
    def list_rooms(self, problem_id: int) -> list[RoomDTO]:
        with self._session_factory() as session:
            rows = session.scalars(
                select(models.Room).where(models.Room.problem_id == problem_id)
            ).all()
            return [self._room_dto(r) for r in rows]

    def create_room(self, problem_id: int, data: RoomWrite) -> RoomDTO:
        with self._session_factory() as session:
            row = models.Room(
                problem_id=problem_id,
                code=data.code,
                name=data.name,
                capacity=data.capacity,
                features=_join(data.features),
                is_virtual=data.is_virtual,
            )
            session.add(row)
            session.commit()
            return self._room_dto(row)

    def update_room(self, room_id: int, data: RoomWrite) -> RoomDTO:
        with self._session_factory() as session:
            row = session.get(models.Room, room_id)
            if row is None:
                raise HTTPException(status_code=404, detail="Sala não encontrada.")
            row.code, row.name, row.capacity = data.code, data.name, data.capacity
            row.features, row.is_virtual = _join(data.features), data.is_virtual
            session.commit()
            return self._room_dto(row)

    def delete_room(self, room_id: int) -> None:
        self._delete(models.Room, room_id, "Sala não encontrada.")

    # --- Docentes ---
    @staticmethod
    def _instructor_dto(row: models.Instructor) -> InstructorDTO:
        return InstructorDTO(
            id=row.id, code=row.code, name=row.name, active=row.active, category=row.category
        )

    def list_instructors(self, problem_id: int) -> list[InstructorDTO]:
        with self._session_factory() as session:
            rows = session.scalars(
                select(models.Instructor).where(models.Instructor.problem_id == problem_id)
            ).all()
            return [self._instructor_dto(r) for r in rows]

    def create_instructor(self, problem_id: int, data: InstructorWrite) -> InstructorDTO:
        with self._session_factory() as session:
            row = models.Instructor(
                problem_id=problem_id,
                code=data.code,
                name=data.name,
                active=data.active,
                category=data.category or None,
            )
            session.add(row)
            session.commit()
            return self._instructor_dto(row)

    def update_instructor(self, instructor_id: int, data: InstructorWrite) -> InstructorDTO:
        with self._session_factory() as session:
            row = session.get(models.Instructor, instructor_id)
            if row is None:
                raise HTTPException(status_code=404, detail="Docente não encontrado.")
            row.code, row.name = data.code, data.name
            row.active, row.category = data.active, (data.category or None)
            session.commit()
            return self._instructor_dto(row)

    def delete_instructor(self, instructor_id: int) -> None:
        self._delete(models.Instructor, instructor_id, "Docente não encontrado.")

    # --- Turmas ---
    def list_groups(self, problem_id: int) -> list[GroupDTO]:
        with self._session_factory() as session:
            rows = session.scalars(
                select(models.StudentGroup).where(models.StudentGroup.problem_id == problem_id)
            ).all()
            return [self._group_dto(r) for r in rows]

    def create_group(self, problem_id: int, data: GroupWrite) -> GroupDTO:
        with self._session_factory() as session:
            row = models.StudentGroup(
                problem_id=problem_id,
                code=data.code,
                name=data.name,
                programme=data.programme,
                year=data.year,
                turno=data.turno,
                size=data.size,
            )
            session.add(row)
            session.commit()
            return self._group_dto(row)

    def update_group(self, group_id: int, data: GroupWrite) -> GroupDTO:
        with self._session_factory() as session:
            row = session.get(models.StudentGroup, group_id)
            if row is None:
                raise HTTPException(status_code=404, detail="Turma não encontrada.")
            row.code, row.name, row.size = data.code, data.name, data.size
            row.programme, row.year, row.turno = data.programme, data.year, data.turno
            session.commit()
            return self._group_dto(row)

    def delete_group(self, group_id: int) -> None:
        self._delete(models.StudentGroup, group_id, "Turma não encontrada.")

    # --- Disciplinas ---
    def list_courses(self, problem_id: int) -> list[CourseDTO]:
        with self._session_factory() as session:
            rows = session.scalars(
                select(models.Course).where(models.Course.problem_id == problem_id)
            ).all()
            return [self._course_dto(session, r) for r in rows]

    def create_course(self, problem_id: int, data: CourseWrite) -> CourseDTO:
        with self._session_factory() as session:
            row = models.Course(
                problem_id=problem_id,
                code=data.code,
                name=data.name,
                programme=data.programme,
                year=data.year,
                instructor_id=self._instructor_id(session, problem_id, data.instructor_code),
                weekly_minutes=self._weekly_from(
                    session, problem_id, data.programme, data.year, data
                ),
                enrollment=data.enrollment,
                online=data.online,
                per_turno=data.per_turno,
                required_features=_join(data.required_features),
            )
            session.add(row)
            session.flush()
            self._set_course_groups(session, problem_id, row.id, data.group_codes)
            session.commit()
            return self._course_dto(session, row)

    def update_course(self, course_id: int, data: CourseWrite) -> CourseDTO:
        with self._session_factory() as session:
            row = session.get(models.Course, course_id)
            if row is None:
                raise HTTPException(status_code=404, detail="Disciplina não encontrada.")
            row.code, row.name = data.code, data.name
            row.programme, row.year = data.programme, data.year
            row.weekly_minutes = self._weekly_from(
                session, row.problem_id, data.programme, data.year, data
            )
            row.enrollment = data.enrollment
            row.online = data.online
            row.per_turno = data.per_turno
            row.required_features = _join(data.required_features)
            row.instructor_id = self._instructor_id(session, row.problem_id, data.instructor_code)
            session.execute(
                delete(models.CourseGroup).where(models.CourseGroup.course_id == row.id)
            )
            self._set_course_groups(session, row.problem_id, row.id, data.group_codes)
            session.commit()
            return self._course_dto(session, row)

    def delete_course(self, course_id: int) -> None:
        self._delete(models.Course, course_id, "Disciplina não encontrada.")

    # --- Blocos (tipologia T/TP/P/PL) de uma disciplina ---
    def list_blocks(self, course_id: int) -> list[BlockDTO]:
        with self._session_factory() as session:
            rows = session.scalars(
                select(models.CourseBlock).where(models.CourseBlock.course_id == course_id)
            ).all()
            return [self._block_dto(session, r) for r in rows]

    def create_block(self, course_id: int, data: BlockWrite) -> BlockDTO:
        with self._session_factory() as session:
            course = session.get(models.Course, course_id)
            if course is None:
                raise HTTPException(status_code=404, detail="Disciplina não encontrada.")
            block = self._build_domain_block(session, course, data)
            row = self._persist_block(session, course, block)
            row.num_turnos = max(1, data.num_turnos)
            session.flush()
            self._set_block_turnos(
                session, course.problem_id, row.id, data.num_turnos, data.turno_instructors
            )
            session.commit()
            return self._block_dto(session, row)

    def update_block(self, block_id: int, data: BlockWrite) -> BlockDTO:
        with self._session_factory() as session:
            row = session.get(models.CourseBlock, block_id)
            if row is None:
                raise HTTPException(status_code=404, detail="Bloco não encontrado.")
            course = session.get(models.Course, row.course_id)
            if course is None:
                raise HTTPException(status_code=404, detail="Disciplina não encontrada.")
            block = self._build_domain_block(session, course, data)
            row.kind = block.kind
            row.instructor_id = self._instructor_id(
                session, course.problem_id, block.instructor_id or None
            )
            row.online = block.online
            row.session_minutes = ";".join(str(m) for m in block.session_minutes)
            row.required_features = _join(list(block.required_features))
            row.num_turnos = max(1, data.num_turnos)
            session.execute(delete(models.BlockGroup).where(models.BlockGroup.block_id == row.id))
            self._set_block_groups(session, course.problem_id, row.id, block.group_ids)
            self._set_block_turnos(
                session, course.problem_id, row.id, data.num_turnos, data.turno_instructors
            )
            session.commit()
            return self._block_dto(session, row)

    def delete_block(self, block_id: int) -> None:
        self._delete(models.CourseBlock, block_id, "Bloco não encontrado.")

    # --- Configuração da instância (regime + dias online por programa) ---
    def get_config(self, problem_id: int) -> ConfigDTO:
        with self._session_factory() as session:
            windows = session.scalars(
                select(models.ShiftWindowRow).where(models.ShiftWindowRow.problem_id == problem_id)
            ).all()
            days = session.scalars(
                select(models.ProgrammeOnlineDayRow).where(
                    models.ProgrammeOnlineDayRow.problem_id == problem_id
                )
            ).all()
            problem = session.get(models.Problem, problem_id)
            breaks = session.scalars(
                select(models.AcademicBreak)
                .where(models.AcademicBreak.problem_id == problem_id)
                .order_by(models.AcademicBreak.start_date)
            ).all()
            progs = session.scalars(
                select(models.Programme)
                .where(models.Programme.problem_id == problem_id)
                .order_by(models.Programme.code)
            ).all()
            return ConfigDTO(
                shift_windows=[
                    ShiftWindowDTO(
                        shift=w.shift,
                        start=w.start_time.strftime("%H:%M"),
                        end=w.end_time.strftime("%H:%M"),
                    )
                    for w in windows
                ],
                online_days=[
                    OnlineDayDTO(programme=d.programme, day=d.day_of_week) for d in days
                ],
                semester_start=(
                    problem.semester_start.isoformat()
                    if problem and problem.semester_start
                    else None
                ),
                ignore_holidays=problem.ignore_holidays if problem else True,
                breaks=[
                    AcademicBreakDTO(
                        label=b.label,
                        start=b.start_date.isoformat(),
                        end=b.end_date.isoformat(),
                    )
                    for b in breaks
                ],
                daily_limits=[
                    DailyLimitDTO(programme=p.code, max_minutes=p.max_daily_minutes)
                    for p in progs
                ],
            )

    def set_config(self, problem_id: int, data: ConfigDTO) -> ConfigDTO:
        with self._session_factory() as session:
            session.execute(
                delete(models.ShiftWindowRow).where(
                    models.ShiftWindowRow.problem_id == problem_id
                )
            )
            session.execute(
                delete(models.ProgrammeOnlineDayRow).where(
                    models.ProgrammeOnlineDayRow.problem_id == problem_id
                )
            )
            for w in data.shift_windows:
                session.add(
                    models.ShiftWindowRow(
                        problem_id=problem_id,
                        shift=w.shift,
                        start_time=time.fromisoformat(w.start),
                        end_time=time.fromisoformat(w.end),
                    )
                )
            for d in data.online_days:
                session.add(
                    models.ProgrammeOnlineDayRow(
                        problem_id=problem_id, programme=d.programme, day_of_week=d.day
                    )
                )
            problem = session.get(models.Problem, problem_id)
            if problem is not None:
                problem.semester_start = (
                    date.fromisoformat(data.semester_start) if data.semester_start else None
                )
                problem.ignore_holidays = data.ignore_holidays
            session.execute(
                delete(models.AcademicBreak).where(models.AcademicBreak.problem_id == problem_id)
            )
            for b in data.breaks:
                session.add(
                    models.AcademicBreak(
                        problem_id=problem_id,
                        label=b.label,
                        start_date=date.fromisoformat(b.start),
                        end_date=date.fromisoformat(b.end),
                    )
                )
            for dl in data.daily_limits:
                prog = session.scalars(
                    select(models.Programme).where(
                        models.Programme.problem_id == problem_id,
                        models.Programme.code == dl.programme,
                    )
                ).first()
                if prog is not None:
                    prog.max_daily_minutes = dl.max_minutes
            session.commit()
            return self.get_config(problem_id)

    # --- Cursos (entidade de configuração) + config por ano ---
    def list_programmes(self, problem_id: int) -> list[ProgrammeDTO]:
        with self._session_factory() as session:
            rows = session.scalars(
                select(models.Programme)
                .where(models.Programme.problem_id == problem_id)
                .order_by(models.Programme.code)
            ).all()
            return [self._programme_dto(session, r) for r in rows]

    def ensure_programmes(self, problem_id: int) -> None:
        """Cria cursos em falta a partir dos programas distintos das disciplinas."""
        with self._session_factory() as session:
            existing = {
                p.code
                for p in session.scalars(
                    select(models.Programme).where(models.Programme.problem_id == problem_id)
                ).all()
            }
            years_by_code: dict[str, int] = {}
            for c in session.scalars(
                select(models.Course).where(models.Course.problem_id == problem_id)
            ).all():
                if c.programme:
                    years_by_code[c.programme] = max(years_by_code.get(c.programme, 1), c.year or 1)
            for code, years in years_by_code.items():
                if code in existing:
                    continue
                prog = models.Programme(problem_id=problem_id, code=code, name=code, years=years)
                session.add(prog)
                session.flush()
                self._sync_year_rows(session, prog.id, years)

            # Sincroniza nº de turnos / dimensão por (curso, ano) a partir das turmas reais.
            turnos: dict[tuple[str, int], set[str]] = {}
            size_of: dict[tuple[str, int], int] = {}
            for g in session.scalars(
                select(models.StudentGroup).where(models.StudentGroup.problem_id == problem_id)
            ).all():
                if g.programme and g.year is not None:
                    key = (g.programme, g.year)
                    if g.turno:
                        turnos.setdefault(key, set()).add(g.turno)
                    size_of.setdefault(key, g.size)
            for prog in session.scalars(
                select(models.Programme).where(models.Programme.problem_id == problem_id)
            ).all():
                for py in session.scalars(
                    select(models.ProgrammeYear).where(
                        models.ProgrammeYear.programme_id == prog.id
                    )
                ).all():
                    key = (prog.code, py.year)
                    py.num_turnos = max(1, len(turnos.get(key, set())))
                    py.turno_size = size_of.get(key, py.turno_size)

            # Janelas de regime por omissão (editáveis em Definições) para o H6 funcionar.
            has_windows = session.scalars(
                select(models.ShiftWindowRow).where(
                    models.ShiftWindowRow.problem_id == problem_id
                )
            ).first()
            if has_windows is None:
                session.add(
                    models.ShiftWindowRow(
                        problem_id=problem_id, shift="diurno",
                        start_time=time(8, 0), end_time=time(19, 0),
                    )
                )
                session.add(
                    models.ShiftWindowRow(
                        problem_id=problem_id, shift="pos_laboral",
                        start_time=time(18, 0), end_time=time(23, 0),
                    )
                )
            session.commit()

    def create_programme(self, problem_id: int, data: ProgrammeWrite) -> ProgrammeDTO:
        with self._session_factory() as session:
            prog = models.Programme(
                problem_id=problem_id, code=data.code, name=data.name, years=data.years
            )
            session.add(prog)
            session.flush()
            self._sync_year_rows(session, prog.id, data.years)
            session.commit()
            return self._programme_dto(session, prog)

    def update_programme(self, programme_id: int, data: ProgrammeWrite) -> ProgrammeDTO:
        with self._session_factory() as session:
            prog = session.get(models.Programme, programme_id)
            if prog is None:
                raise HTTPException(status_code=404, detail="Curso não encontrado.")
            prog.code, prog.name, prog.years = data.code, data.name, data.years
            self._sync_year_rows(session, prog.id, data.years)
            session.commit()
            return self._programme_dto(session, prog)

    def delete_programme(self, programme_id: int) -> None:
        self._delete(models.Programme, programme_id, "Curso não encontrado.")

    def set_programme_years(
        self, programme_id: int, years: list[ProgrammeYearDTO]
    ) -> ProgrammeDTO:
        with self._session_factory() as session:
            prog = session.get(models.Programme, programme_id)
            if prog is None:
                raise HTTPException(status_code=404, detail="Curso não encontrado.")
            by_year = {
                r.year: r
                for r in session.scalars(
                    select(models.ProgrammeYear).where(
                        models.ProgrammeYear.programme_id == programme_id
                    )
                ).all()
            }
            for cfg in years:
                row = by_year.get(cfg.year)
                if row is None:
                    row = models.ProgrammeYear(programme_id=programme_id, year=cfg.year)
                    session.add(row)
                row.period = cfg.period
                row.saturday = cfg.saturday
                row.num_turnos = cfg.num_turnos
                row.turno_size = cfg.turno_size
                row.semanas_letivas = max(1, cfg.semanas_letivas)
            session.commit()
            return self._programme_dto(session, prog)

    def _sync_year_rows(self, session: Session, programme_id: int, years: int) -> None:
        """Garante uma linha de config por ano 1..years (cria em falta, apaga extras)."""
        rows = session.scalars(
            select(models.ProgrammeYear).where(models.ProgrammeYear.programme_id == programme_id)
        ).all()
        present = {r.year for r in rows}
        for year in range(1, years + 1):
            if year not in present:
                session.add(models.ProgrammeYear(programme_id=programme_id, year=year))
        for row in rows:
            if row.year > years:
                session.delete(row)

    def _programme_dto(self, session: Session, row: models.Programme) -> ProgrammeDTO:
        years = session.scalars(
            select(models.ProgrammeYear)
            .where(models.ProgrammeYear.programme_id == row.id)
            .order_by(models.ProgrammeYear.year)
        ).all()
        return ProgrammeDTO(
            id=row.id,
            code=row.code,
            name=row.name,
            years=row.years,
            year_config=[
                ProgrammeYearDTO(
                    year=y.year,
                    period=y.period,
                    saturday=y.saturday,
                    num_turnos=y.num_turnos,
                    turno_size=y.turno_size,
                    semanas_letivas=y.semanas_letivas,
                )
                for y in years
            ],
        )

    # --- Helpers ---
    def _semanas_letivas(
        self, session: Session, problem_id: int, programme: str | None, year: int | None
    ) -> int:
        """Semanas letivas da config do (curso, ano); 13 por omissão."""
        if not programme or year is None:
            return 13
        prog = session.scalars(
            select(models.Programme).where(
                models.Programme.problem_id == problem_id, models.Programme.code == programme
            )
        ).first()
        if prog is None:
            return 13
        py = session.scalars(
            select(models.ProgrammeYear).where(
                models.ProgrammeYear.programme_id == prog.id, models.ProgrammeYear.year == year
            )
        ).first()
        return py.semanas_letivas if py and py.semanas_letivas else 13

    def _weekly_from(
        self,
        session: Session,
        problem_id: int,
        programme: str | None,
        year: int | None,
        data: CourseWrite,
    ) -> int:
        """Carga semanal da disciplina: de ``total_minutes`` (÷ semanas) ou o valor semanal dado."""
        if data.total_minutes is not None:
            weeks = self._semanas_letivas(session, problem_id, programme, year)
            return max(1, round(data.total_minutes / weeks))
        return data.weekly_minutes

    def _delete(self, model: type[models.Base], entity_id: int, missing: str) -> None:
        with self._session_factory() as session:
            row = session.get(model, entity_id)
            if row is None:
                raise HTTPException(status_code=404, detail=missing)
            session.delete(row)
            session.commit()

    def _instructor_id(self, session: Session, problem_id: int, code: str | None) -> int | None:
        if not code:
            return None
        row = session.scalars(
            select(models.Instructor).where(
                models.Instructor.problem_id == problem_id, models.Instructor.code == code
            )
        ).first()
        return row.id if row else None

    def _set_course_groups(
        self, session: Session, problem_id: int, course_id: int, codes: list[str]
    ) -> None:
        for code in codes:
            group = session.scalars(
                select(models.StudentGroup).where(
                    models.StudentGroup.problem_id == problem_id,
                    models.StudentGroup.code == code,
                )
            ).first()
            if group is not None:
                session.add(models.CourseGroup(course_id=course_id, group_id=group.id))

    def _room_dto(self, row: models.Room) -> RoomDTO:
        return RoomDTO(
            id=row.id,
            code=row.code,
            name=row.name,
            capacity=row.capacity,
            features=_split(row.features),
            is_virtual=row.is_virtual,
        )

    def _group_dto(self, row: models.StudentGroup) -> GroupDTO:
        return GroupDTO(
            id=row.id,
            code=row.code,
            name=row.name,
            programme=row.programme,
            year=row.year,
            turno=row.turno,
            size=row.size,
        )

    def _course_dto(self, session: Session, row: models.Course) -> CourseDTO:
        group_codes = list(
            session.scalars(
                select(models.StudentGroup.code)
                .join(models.CourseGroup, models.CourseGroup.group_id == models.StudentGroup.id)
                .where(models.CourseGroup.course_id == row.id)
            ).all()
        )
        instructor_code: str | None = None
        if row.instructor_id is not None:
            instr = session.get(models.Instructor, row.instructor_id)
            instructor_code = instr.code if instr else None
        weeks = self._semanas_letivas(session, row.problem_id, row.programme, row.year)
        return CourseDTO(
            id=row.id,
            code=row.code,
            name=row.name,
            programme=row.programme,
            year=row.year,
            instructor_code=instructor_code,
            group_codes=group_codes,
            weekly_minutes=row.weekly_minutes,
            total_minutes=row.weekly_minutes * weeks,
            semanas_letivas=weeks,
            enrollment=row.enrollment,
            online=row.online,
            per_turno=row.per_turno,
            required_features=_split(row.required_features),
        )

    def _audience_codes(
        self, session: Session, course: models.Course, turno: str | None
    ) -> tuple[tuple[str, ...], str | None]:
        """Turmas do ano (T/TP) e a turma do turno (P/PL) da disciplina, por códigos."""
        groups = session.scalars(
            select(models.StudentGroup).where(
                models.StudentGroup.problem_id == course.problem_id
            )
        ).all()
        same_year = [
            g for g in groups if g.programme == course.programme and g.year == course.year
        ]
        turnos = tuple(g.code for g in same_year if g.turno)
        year_only = tuple(g.code for g in same_year if not g.turno)
        turno_group_id = next((g.code for g in same_year if g.turno == turno), None)
        return (turnos or year_only), turno_group_id

    def _build_domain_block(
        self, session: Session, course: models.Course, data: BlockWrite
    ) -> TeachingBlock:
        year_group_ids, turno_group_id = self._audience_codes(session, course, data.turno)
        if data.period_total_minutes is not None:
            weeks = self._semanas_letivas(
                session, course.problem_id, course.programme, course.year
            )
            total = max(1, round(data.period_total_minutes / weeks))
        elif data.total_minutes is not None:
            total = data.total_minutes
        else:
            total = sum(data.session_minutes) if data.session_minutes else 0
        return build_block(
            data.kind,
            data.instructor_code or "",
            total,
            year_group_ids=year_group_ids,
            turno_group_id=turno_group_id,
            online=data.online,
            session_minutes=tuple(data.session_minutes) if data.session_minutes else None,
            extra_features=frozenset(data.extra_features),
        )

    def _persist_block(
        self, session: Session, course: models.Course, block: TeachingBlock
    ) -> models.CourseBlock:
        row = models.CourseBlock(
            course_id=course.id,
            kind=block.kind,
            instructor_id=self._instructor_id(
                session, course.problem_id, block.instructor_id or None
            ),
            online=block.online,
            session_minutes=";".join(str(m) for m in block.session_minutes),
            required_features=_join(list(block.required_features)),
        )
        session.add(row)
        session.flush()
        self._set_block_groups(session, course.problem_id, row.id, block.group_ids)
        return row

    def _set_block_groups(
        self, session: Session, problem_id: int, block_id: int, codes: tuple[str, ...]
    ) -> None:
        for code in codes:
            group = session.scalars(
                select(models.StudentGroup).where(
                    models.StudentGroup.problem_id == problem_id,
                    models.StudentGroup.code == code,
                )
            ).first()
            if group is not None:
                session.add(models.BlockGroup(block_id=block_id, group_id=group.id))

    def _set_block_turnos(
        self,
        session: Session,
        problem_id: int,
        block_id: int,
        num_turnos: int,
        instructor_codes: list[str | None],
    ) -> None:
        """Reescreve os docentes por turno de um bloco. Comum (``num_turnos<=1``) não tem registos."""
        session.execute(
            delete(models.BlockTurno).where(models.BlockTurno.block_id == block_id)
        )
        if num_turnos <= 1:
            return
        for k in range(1, num_turnos + 1):
            code = instructor_codes[k - 1] if k - 1 < len(instructor_codes) else None
            session.add(
                models.BlockTurno(
                    block_id=block_id,
                    turno_index=k,
                    instructor_id=self._instructor_id(session, problem_id, code),
                )
            )

    def _block_dto(self, session: Session, row: models.CourseBlock) -> BlockDTO:
        instructor_code: str | None = None
        if row.instructor_id is not None:
            instr = session.get(models.Instructor, row.instructor_id)
            instructor_code = instr.code if instr else None
        group_codes = list(
            session.scalars(
                select(models.StudentGroup.code)
                .join(models.BlockGroup, models.BlockGroup.group_id == models.StudentGroup.id)
                .where(models.BlockGroup.block_id == row.id)
            ).all()
        )
        turno_rows = session.scalars(
            select(models.BlockTurno)
            .where(models.BlockTurno.block_id == row.id)
            .order_by(models.BlockTurno.turno_index)
        ).all()
        turno_instructors: list[str | None] = []
        for tr in turno_rows:
            tc: str | None = None
            if tr.instructor_id is not None:
                ti = session.get(models.Instructor, tr.instructor_id)
                tc = ti.code if ti else None
            turno_instructors.append(tc)
        sessions = [int(x) for x in row.session_minutes.split(";") if x.strip()]
        course = session.get(models.Course, row.course_id)
        weeks = self._semanas_letivas(
            session,
            course.problem_id if course else 0,
            course.programme if course else None,
            course.year if course else None,
        )
        return BlockDTO(
            id=row.id,
            kind=row.kind,
            instructor_code=instructor_code,
            online=row.online,
            session_minutes=sessions,
            group_codes=group_codes,
            required_features=_split(row.required_features),
            num_turnos=row.num_turnos,
            turno_instructors=turno_instructors,
            period_total_minutes=sum(sessions) * weeks,
        )
