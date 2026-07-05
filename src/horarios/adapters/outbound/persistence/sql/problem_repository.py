"""Repositório SQL de instâncias (implementa ``ProblemRepository``).

Converte entre o modelo de domínio e as tabelas ORM. O id do domínio corresponde à coluna
``code``; a PK ``id`` da BD é interna. Os eventos não são guardados — derivam-se das disciplinas
(``weekly_sessions``) ao carregar, tal como no importador de Excel.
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
    Room,
    StudentGroup,
    TimeSlot,
)


def _split(value: str) -> frozenset[str]:
    return frozenset(part.strip() for part in value.split(";") if part.strip())


def _join(values: frozenset[str]) -> str:
    return ";".join(sorted(values))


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
                    problem_id=prob.id, code=instructor.id, name=instructor.name
                )
                session.add(instr_row)
                session.flush()
                instructor_ids[instructor.id] = instr_row.id
                for slot in instructor.unavailability:
                    session.add(self._slot_row(instr_row.id, "unavailable", slot))
                for slot in instructor.preferences:
                    session.add(self._slot_row(instr_row.id, "preferred", slot))

            group_ids: dict[str, int] = {}
            for group in problem.groups:
                group_row = models.StudentGroup(
                    problem_id=prob.id, code=group.id, name=group.name, size=group.size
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
                    instructor_id=instructor_ids.get(course.instructor_id),
                    weekly_sessions=course.weekly_sessions,
                    session_minutes=course.session_minutes,
                    online=course.online,
                    required_features=_join(course.required_features),
                )
                session.add(course_row)
                session.flush()
                for gid in course.group_ids:
                    session.add(
                        models.CourseGroup(course_id=course_row.id, group_id=group_ids[gid])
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

            instructor_rows = session.scalars(
                select(models.Instructor).where(models.Instructor.problem_id == problem_id)
            ).all()
            code_by_instructor_id = {i.id: i.code for i in instructor_rows}
            instructors = tuple(self._to_instructor(session, i) for i in instructor_rows)

            course_rows = session.scalars(
                select(models.Course).where(models.Course.problem_id == problem_id)
            ).all()
            courses: list[Course] = []
            events: list[Event] = []
            for row in course_rows:
                group_codes = tuple(
                    code_by_group_id[cg.group_id]
                    for cg in session.scalars(
                        select(models.CourseGroup).where(models.CourseGroup.course_id == row.id)
                    ).all()
                )
                instructor_id = (
                    code_by_instructor_id.get(row.instructor_id, "")
                    if row.instructor_id is not None
                    else ""
                )
                courses.append(
                    Course(
                        id=row.code,
                        name=row.name,
                        programme=row.programme or "",
                        year=row.year,
                        instructor_id=instructor_id,
                        group_ids=group_codes,
                        weekly_sessions=row.weekly_sessions,
                        session_minutes=row.session_minutes,
                        online=row.online,
                        required_features=_split(row.required_features),
                    )
                )
                for n in range(1, row.weekly_sessions + 1):
                    events.append(Event(id=f"{row.code}#{n}", course_id=row.code))

            return Problem(
                rooms=rooms,
                instructors=instructors,
                groups=groups,
                courses=tuple(courses),
                events=tuple(events),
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
            id=row.code, name=row.name, unavailability=unavailable, preferences=preferred
        )

    def _to_slot(self, row: models.InstructorSlot) -> TimeSlot:
        return TimeSlot(day=Day(row.day_of_week), start=row.start_time, end=row.end_time)
