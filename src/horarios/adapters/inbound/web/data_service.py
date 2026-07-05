"""Serviço de dados da API: CRUD das entidades de um problema (edição live).

Opera diretamente sobre o ORM e devolve DTOs. Usado pela página de Configuração para importar,
listar e editar salas, docentes, turmas e disciplinas, persistindo em BD.
"""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from horarios.adapters.inbound.web.schemas import (
    CourseDTO,
    CourseWrite,
    GroupDTO,
    GroupWrite,
    InstructorDTO,
    InstructorWrite,
    ProblemDTO,
    RoomDTO,
    RoomWrite,
)
from horarios.adapters.outbound.persistence.sql import models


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
    def list_instructors(self, problem_id: int) -> list[InstructorDTO]:
        with self._session_factory() as session:
            rows = session.scalars(
                select(models.Instructor).where(models.Instructor.problem_id == problem_id)
            ).all()
            return [InstructorDTO(id=r.id, code=r.code, name=r.name) for r in rows]

    def create_instructor(self, problem_id: int, data: InstructorWrite) -> InstructorDTO:
        with self._session_factory() as session:
            row = models.Instructor(problem_id=problem_id, code=data.code, name=data.name)
            session.add(row)
            session.commit()
            return InstructorDTO(id=row.id, code=row.code, name=row.name)

    def update_instructor(self, instructor_id: int, data: InstructorWrite) -> InstructorDTO:
        with self._session_factory() as session:
            row = session.get(models.Instructor, instructor_id)
            if row is None:
                raise HTTPException(status_code=404, detail="Docente não encontrado.")
            row.code, row.name = data.code, data.name
            session.commit()
            return InstructorDTO(id=row.id, code=row.code, name=row.name)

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
                weekly_sessions=data.weekly_sessions,
                session_minutes=data.session_minutes,
                online=data.online,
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
            row.weekly_sessions, row.session_minutes = data.weekly_sessions, data.session_minutes
            row.online = data.online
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

    # --- Helpers ---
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
        return CourseDTO(
            id=row.id,
            code=row.code,
            name=row.name,
            programme=row.programme,
            year=row.year,
            instructor_code=instructor_code,
            group_codes=group_codes,
            weekly_sessions=row.weekly_sessions,
            session_minutes=row.session_minutes,
            online=row.online,
            required_features=_split(row.required_features),
        )
