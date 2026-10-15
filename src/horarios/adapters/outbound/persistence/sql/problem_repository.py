"""Repositório SQL de instâncias (implementa ``ProblemRepository``).

Converte entre o modelo de domínio e as tabelas ORM. O id do domínio corresponde à coluna
``code``; a PK ``id`` da BD é interna. Os eventos não são guardados — derivam-se das disciplinas
(carga semanal partida em sessões, ou dos blocos) ao carregar, tal como no importador de Excel.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from horarios.adapters.outbound.persistence.sql import models
from horarios.domain.model import (
    Course,
    Day,
    Event,
    Instructor,
    Problem,
    ProgrammeOnlineDay,
    Room,
    ShiftWindow,
    StudentGroup,
    TeachingBlock,
    TimeSlot,
)
from horarios.domain.services.session_packing import pack_sessions
from horarios.domain.services.turnos import (
    expand_common_audience,
    split_block,
    turno_group_ids,
)


def _split(value: str) -> frozenset[str]:
    return frozenset(part.strip() for part in value.split(";") if part.strip())


def _join(values: frozenset[str]) -> str:
    return ";".join(sorted(values))


def group_turno(code: str, programme: str | None, year: int | None) -> str | None:
    """Turno a partir do código da turma: 'INF1-TA' -> 'TA'.

    Só aplica quando o código segue o padrão ``<programa><ano>[-<turno>]`` (licenciaturas).
    Códigos de mestrado como ``MCF-CDGE`` (sem ano) ficam sem turno.
    """
    if not programme or year is None:
        return None
    prefix = f"{programme}{year}"
    if code.upper().startswith(prefix.upper()):
        return code[len(prefix) :].lstrip("-") or None
    return None


class SqlProblemRepository:
    """Persistência de instâncias em SQL (MySQL em produção, SQLite nos testes)."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def save(self, name: str, problem: Problem) -> int:
        with self._session_factory() as session:
            prob = models.Problem(name=name)
            session.add(prob)
            session.flush()

            for room in problem.rooms:
                session.add(
                    models.Room(
                        problem_id=prob.id,
                        code=room.id,
                        name=room.name,
                        capacity=room.capacity,
                        features=_join(room.features),
                        is_virtual=room.is_virtual,
                    )
                )

            instructor_ids: dict[str, int] = {}
            for instructor in problem.instructors:
                instr_row = models.Instructor(
                    problem_id=prob.id,
                    code=instructor.id,
                    name=instructor.name,
                    active=instructor.active,
                    category=instructor.category,
                )
                session.add(instr_row)
                session.flush()
                instructor_ids[instructor.id] = instr_row.id
                for slot in instructor.unavailability:
                    session.add(self._slot_row(instr_row.id, "unavailable", slot))
                for slot in instructor.preferences:
                    session.add(self._slot_row(instr_row.id, "preferred", slot))

            # programa/ano de cada turma vêm das disciplinas que a referenciam.
            group_attrs: dict[str, tuple[str | None, int | None]] = {}
            for course in problem.courses:
                for gid in course.group_ids:
                    if group_attrs.get(gid, (None, None))[0] is None:
                        group_attrs[gid] = (course.programme or None, course.year)

            group_ids: dict[str, int] = {}
            for group in problem.groups:
                prog, year = group_attrs.get(group.id, (None, None))
                group_row = models.StudentGroup(
                    problem_id=prob.id,
                    code=group.id,
                    name=group.name,
                    programme=prog,
                    year=year,
                    turno=group_turno(group.id, prog, year),
                    size=group.size,
                )
                session.add(group_row)
                session.flush()
                group_ids[group.id] = group_row.id

            for course in problem.courses:
                course_row = models.Course(
                    problem_id=prob.id,
                    code=course.id,
                    name=course.name,
                    programme=course.programme,
                    year=course.year,
                    instructor_id=(
                        instructor_ids.get(course.instructor_id)
                        if course.instructor_id is not None
                        else None
                    ),
                    weekly_minutes=course.weekly_minutes,
                    enrollment=course.enrollment,
                    online=course.online,
                    per_turno=course.per_turno,
                    required_features=_join(course.required_features),
                )
                session.add(course_row)
                session.flush()
                # Subgrupos derivados (INF2§k) não são turmas da BD — ignoram-se ao gravar.
                for gid in course.group_ids:
                    if gid in group_ids:
                        session.add(
                            models.CourseGroup(course_id=course_row.id, group_id=group_ids[gid])
                        )
                for block in course.blocks:
                    block_row = models.CourseBlock(
                        course_id=course_row.id,
                        kind=block.kind,
                        instructor_id=(
                            instructor_ids.get(block.instructor_id)
                            if block.instructor_id is not None
                            else None
                        ),
                        online=block.online,
                        session_minutes=";".join(str(m) for m in block.session_minutes),
                        required_features=_join(block.required_features),
                        num_turnos=block.num_turnos,
                    )
                    session.add(block_row)
                    session.flush()
                    for gid in block.group_ids:
                        if gid in group_ids:
                            session.add(
                                models.BlockGroup(block_id=block_row.id, group_id=group_ids[gid])
                            )

            for window in problem.shift_windows:
                session.add(
                    models.ShiftWindowRow(
                        problem_id=prob.id,
                        shift=window.shift,
                        start_time=window.start,
                        end_time=window.end,
                    )
                )
            for online_day in problem.online_days:
                session.add(
                    models.ProgrammeOnlineDayRow(
                        problem_id=prob.id,
                        programme=online_day.programme,
                        day_of_week=int(online_day.day),
                    )
                )

            session.commit()
            return prob.id

    def load(self, problem_id: int) -> Problem:
        with self._session_factory() as session:
            if session.get(models.Problem, problem_id) is None:
                raise LookupError(f"Instância {problem_id} não encontrada.")

            room_rows = session.scalars(
                select(models.Room).where(models.Room.problem_id == problem_id)
            ).all()
            rooms = tuple(
                Room(
                    id=r.code,
                    name=r.name,
                    capacity=r.capacity,
                    features=_split(r.features),
                    is_virtual=r.is_virtual,
                )
                for r in room_rows
            )

            group_rows = session.scalars(
                select(models.StudentGroup).where(models.StudentGroup.problem_id == problem_id)
            ).all()
            code_by_group_id = {g.id: g.code for g in group_rows}
            groups = tuple(StudentGroup(id=g.code, name=g.name, size=g.size) for g in group_rows)

            # Turnos por (curso, ano) e o turno de cada turma (None = turma do ano inteiro).
            turnos_by_year: dict[tuple[str, int], list[str]] = {}
            turno_of_group = {g.code: g.turno for g in group_rows}
            for g in group_rows:
                if g.turno and g.programme and g.year is not None:
                    turnos_by_year.setdefault((g.programme, g.year), []).append(g.code)

            instructor_rows = session.scalars(
                select(models.Instructor).where(models.Instructor.problem_id == problem_id)
            ).all()
            code_by_instructor_id = {i.id: i.code for i in instructor_rows}
            instructors = tuple(self._to_instructor(session, i) for i in instructor_rows)

            shift_windows = tuple(
                ShiftWindow(shift=w.shift, start=w.start_time, end=w.end_time)
                for w in session.scalars(
                    select(models.ShiftWindowRow).where(
                        models.ShiftWindowRow.problem_id == problem_id
                    )
                ).all()
            )
            online_days = tuple(
                ProgrammeOnlineDay(programme=od.programme, day=Day(od.day_of_week))
                for od in session.scalars(
                    select(models.ProgrammeOnlineDayRow).where(
                        models.ProgrammeOnlineDayRow.problem_id == problem_id
                    )
                ).all()
            )

            # Regime (período) e sábado por (curso, ano), da config de cursos.
            year_cfg: dict[tuple[str, int], tuple[str, bool]] = {}
            daily_limits: list[tuple[str, int]] = []
            for prog in session.scalars(
                select(models.Programme).where(models.Programme.problem_id == problem_id)
            ).all():
                if prog.max_daily_minutes is not None:
                    daily_limits.append((prog.code, prog.max_daily_minutes))
                for y in session.scalars(
                    select(models.ProgrammeYear).where(
                        models.ProgrammeYear.programme_id == prog.id
                    )
                ).all():
                    year_cfg[(prog.code, y.year)] = (y.period, y.saturday)

            course_rows = session.scalars(
                select(models.Course).where(models.Course.problem_id == problem_id)
            ).all()

            # Pré-passagem (Fase 2): nº de turnos por coorte, do ``num_turnos`` dos blocos.
            # A coorte de uma disciplina é a sua 1ª turma. Para cada coorte com desdobramentos
            # cria-se a partição consistente de subgrupos (turmas em memória) INF2§1..§N.
            size_by_cohort = {g.code: g.size for g in group_rows}
            cohort_by_course: dict[int, str | None] = {}
            max_turnos: dict[str, int] = {}
            groups_of_course: dict[int, tuple[str, ...]] = {}
            for row in course_rows:
                gcs = tuple(
                    code_by_group_id[cg.group_id]
                    for cg in session.scalars(
                        select(models.CourseGroup).where(models.CourseGroup.course_id == row.id)
                    ).all()
                )
                groups_of_course[row.id] = gcs
                cohort = gcs[0] if gcs else None
                cohort_by_course[row.id] = cohort
                if cohort is not None:
                    for b in session.scalars(
                        select(models.CourseBlock).where(models.CourseBlock.course_id == row.id)
                    ).all():
                        if b.num_turnos > 1:
                            max_turnos[cohort] = max(max_turnos.get(cohort, 1), b.num_turnos)

            subgroups_by_cohort: dict[str, tuple[str, ...]] = {
                c: turno_group_ids(c, n) for c, n in max_turnos.items()
            }
            subgroup_rows: list[StudentGroup] = []
            for c, subs in subgroups_by_cohort.items():
                n = len(subs)
                per = max(1, -(-size_by_cohort.get(c, n) // n))  # ceil(dimensão da coorte / N)
                for k, sid in enumerate(subs, start=1):
                    subgroup_rows.append(StudentGroup(id=sid, name=f"{c} T{k}", size=per))
            groups = groups + tuple(subgroup_rows)

            courses: list[Course] = []
            events: list[Event] = []
            for row in course_rows:
                group_codes = groups_of_course[row.id]
                instructor_id = (
                    code_by_instructor_id.get(row.instructor_id)
                    if row.instructor_id is not None
                    else None
                )
                blocks = self._course_blocks(
                    session,
                    row,
                    cohort_by_course[row.id],
                    subgroups_by_cohort,
                    code_by_instructor_id,
                    code_by_group_id,
                )
                period, saturday = year_cfg.get((row.programme or "", row.year or 1), (None, False))
                features = _split(row.required_features)
                turnos = turnos_by_year.get((row.programme or "", row.year or 0), [])

                # Audiência comum: expandir a coorte do ano inteiro para a sua partição em turnos,
                # para detetar conflitos com aulas por turno (aposenta a coorte inteira). Caminho
                # legado (turmas-turno na BD) e caminho novo (subgrupos derivados de blocos).
                if turnos and not row.per_turno:
                    expanded: list[str] = []
                    for gc in group_codes:
                        expanded.extend(turnos if turno_of_group.get(gc) is None else [gc])
                    group_codes = tuple(dict.fromkeys(expanded))
                group_codes = expand_common_audience(group_codes, subgroups_by_cohort)

                if row.per_turno and not blocks and len(turnos) >= 2:
                    # Desdobrar por turno: uma série de aulas (e uma disciplina) por turno.
                    for turno_code in turnos:
                        cid = f"{row.code}-{turno_code.rsplit('-', 1)[-1]}"
                        courses.append(
                            Course(
                                id=cid,
                                name=row.name,
                                programme=row.programme or "",
                                year=row.year,
                                instructor_id=instructor_id,
                                group_ids=(turno_code,),
                                weekly_minutes=row.weekly_minutes,
                                online=row.online,
                                per_turno=True,
                                required_features=features,
                                shift=period,
                                saturday=saturday,
                            )
                        )
                        for i in range(len(pack_sessions(row.weekly_minutes))):
                            events.append(
                                Event(id=f"{cid}#{i + 1}", course_id=cid, session_index=i)
                            )
                    continue

                courses.append(
                    Course(
                        id=row.code,
                        name=row.name,
                        programme=row.programme or "",
                        year=row.year,
                        instructor_id=instructor_id,
                        group_ids=group_codes,
                        weekly_minutes=row.weekly_minutes,
                        enrollment=row.enrollment,
                        online=row.online,
                        per_turno=row.per_turno,
                        required_features=features,
                        shift=period,
                        saturday=saturday,
                        blocks=blocks,
                    )
                )
                if blocks:
                    for bi, block in enumerate(blocks):
                        for sj in range(len(block.session_minutes)):
                            events.append(
                                Event(
                                    id=f"{row.code}#{block.kind}{bi}s{sj}",
                                    course_id=row.code,
                                    block_index=bi,
                                    session_index=sj,
                                )
                            )
                else:
                    for i in range(len(pack_sessions(row.weekly_minutes))):
                        events.append(
                            Event(id=f"{row.code}#{i + 1}", course_id=row.code, session_index=i)
                        )

            return Problem(
                rooms=rooms,
                instructors=instructors,
                groups=groups,
                courses=tuple(courses),
                events=tuple(events),
                shift_windows=shift_windows,
                online_days=online_days,
                daily_limits=tuple(daily_limits),
            )

    def list_problems(self) -> list[tuple[int, str]]:
        with self._session_factory() as session:
            rows = session.scalars(select(models.Problem)).all()
            return [(p.id, p.name) for p in rows]

    def _slot_row(self, instructor_id: int, kind: str, slot: TimeSlot) -> models.InstructorSlot:
        return models.InstructorSlot(
            instructor_id=instructor_id,
            kind=kind,
            day_of_week=int(slot.day),
            start_time=slot.start,
            end_time=slot.end,
        )

    def _to_instructor(self, session: Session, row: models.Instructor) -> Instructor:
        slots = session.scalars(
            select(models.InstructorSlot).where(models.InstructorSlot.instructor_id == row.id)
        ).all()
        unavailable = frozenset(self._to_slot(s) for s in slots if s.kind == "unavailable")
        preferred = frozenset(self._to_slot(s) for s in slots if s.kind == "preferred")
        return Instructor(
            id=row.code,
            name=row.name,
            active=row.active,
            category=row.category,
            unavailability=unavailable,
            preferences=preferred,
        )

    def _to_slot(self, row: models.InstructorSlot) -> TimeSlot:
        return TimeSlot(day=Day(row.day_of_week), start=row.start_time, end=row.end_time)

    def _to_block(
        self,
        session: Session,
        row: models.CourseBlock,
        code_by_instructor_id: dict[int, str],
        code_by_group_id: dict[int, str],
    ) -> TeachingBlock:
        instructor_id = (
            code_by_instructor_id.get(row.instructor_id)
            if row.instructor_id is not None
            else None
        )
        sessions = tuple(int(x) for x in row.session_minutes.split(";") if x.strip())
        group_codes = tuple(
            code_by_group_id[bg.group_id]
            for bg in session.scalars(
                select(models.BlockGroup).where(models.BlockGroup.block_id == row.id)
            ).all()
        )
        return TeachingBlock(
            kind=row.kind,
            instructor_id=instructor_id,
            session_minutes=sessions,
            group_ids=group_codes,
            online=row.online,
            required_features=_split(row.required_features),
            num_turnos=row.num_turnos,
        )

    def _turno_instructors(
        self,
        session: Session,
        block_row: models.CourseBlock,
        code_by_instructor_id: dict[int, str],
    ) -> list[str | None]:
        """Docentes por turno de um bloco desdobrado (ordenados por ``turno_index``).

        Preenche ``num_turnos`` posições; turnos sem registo ou sem docente ficam ``None``
        (a contratar). O docente-base do bloco serve de omissão quando não há registos.
        """
        rows = session.scalars(
            select(models.BlockTurno)
            .where(models.BlockTurno.block_id == block_row.id)
            .order_by(models.BlockTurno.turno_index)
        ).all()
        base = (
            code_by_instructor_id.get(block_row.instructor_id)
            if block_row.instructor_id is not None
            else None
        )
        by_index = {
            r.turno_index: (
                code_by_instructor_id.get(r.instructor_id)
                if r.instructor_id is not None
                else None
            )
            for r in rows
        }
        if not by_index:
            return [base for _ in range(block_row.num_turnos)]
        return [by_index.get(k, base) for k in range(1, block_row.num_turnos + 1)]

    def _course_blocks(
        self,
        session: Session,
        course_row: models.Course,
        cohort_code: str | None,
        subgroups_by_cohort: dict[str, tuple[str, ...]],
        code_by_instructor_id: dict[int, str],
        code_by_group_id: dict[int, str],
    ) -> tuple[TeachingBlock, ...]:
        """Blocos de uma disciplina, com os desdobrados expandidos num bloco por turno.

        Blocos comuns (``num_turnos<=1``) têm a audiência expandida para os subgrupos da coorte,
        tal como a audiência da disciplina homogénea.
        """
        out: list[TeachingBlock] = []
        block_rows = session.scalars(
            select(models.CourseBlock)
            .where(models.CourseBlock.course_id == course_row.id)
            .order_by(models.CourseBlock.id)
        ).all()
        for b in block_rows:
            base = self._to_block(session, b, code_by_instructor_id, code_by_group_id)
            if b.num_turnos > 1 and cohort_code is not None:
                instrs = self._turno_instructors(session, b, code_by_instructor_id)
                out.extend(split_block(base, cohort_code, instrs))
            else:
                audience = expand_common_audience(base.group_ids, subgroups_by_cohort)
                if not audience and cohort_code is not None:
                    # Bloco comum sem audiência explícita -> toda a coorte (expandida se tiver turnos).
                    audience = expand_common_audience((cohort_code,), subgroups_by_cohort)
                out.append(
                    base.model_copy(update={"group_ids": audience})
                    if audience != base.group_ids
                    else base
                )
        return tuple(out)
