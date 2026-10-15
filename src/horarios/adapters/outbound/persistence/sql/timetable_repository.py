"""Repositório SQL de versões de horários (implementa ``TimetableRepository``).

Cada ``Assignment`` do domínio é guardado tal e qual (event_id + slot + código de sala),
tornando cada versão um snapshot autossuficiente. As versões ligam-se em árvore por
``parent_id`` (ramos e cenários).
"""

from __future__ import annotations

from sqlalchemy import delete as sa_delete
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from horarios.adapters.outbound.persistence.sql import models
from horarios.application.ports.outbound.timetable_repository import StoredChange, VersionMeta
from horarios.domain.model import Assignment, Day, TimeSlot, Timetable
from horarios.domain.services.scenario import ScenarioChange


class SqlTimetableRepository:
    """Persistência de versões de horários em SQL (MySQL em produção, SQLite nos testes)."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def save(
        self,
        problem_id: int,
        timetable: Timetable,
        *,
        name: str | None = None,
        kind: str = "generated",
        parent_id: int | None = None,
        hard_violations: int | None = None,
        soft_penalty: float | None = None,
        placed: int | None = None,
        total_events: int | None = None,
    ) -> int:
        with self._session_factory() as session:
            row = models.Timetable(
                problem_id=problem_id,
                parent_id=parent_id,
                name=name,
                kind=kind,
                hard_violations=hard_violations,
                soft_penalty=soft_penalty,
                placed=placed,
                total_events=total_events,
            )
            session.add(row)
            session.flush()
            for a in timetable.assignments:
                session.add(
                    models.Assignment(
                        timetable_id=row.id,
                        event_id=a.event_id,
                        room_id=a.room_id,
                        day_of_week=int(a.slot.day),
                        start_time=a.slot.start,
                        end_time=a.slot.end,
                    )
                )
            session.commit()
            return row.id

    def load(self, timetable_id: int) -> Timetable:
        with self._session_factory() as session:
            if session.get(models.Timetable, timetable_id) is None:
                raise LookupError(f"Versão {timetable_id} não encontrada.")
            rows = session.scalars(
                select(models.Assignment).where(models.Assignment.timetable_id == timetable_id)
            ).all()
            assignments = tuple(
                Assignment(
                    event_id=r.event_id,
                    slot=TimeSlot(day=Day(r.day_of_week), start=r.start_time, end=r.end_time),
                    room_id=r.room_id,
                )
                for r in rows
            )
            return Timetable(assignments=assignments)

    def get_meta(self, timetable_id: int) -> VersionMeta:
        with self._session_factory() as session:
            row = session.get(models.Timetable, timetable_id)
            if row is None:
                raise LookupError(f"Versão {timetable_id} não encontrada.")
            return self._meta(row)

    def list_versions(self, problem_id: int) -> list[VersionMeta]:
        with self._session_factory() as session:
            rows = session.scalars(
                select(models.Timetable)
                .where(models.Timetable.problem_id == problem_id)
                .order_by(models.Timetable.created_at.desc(), models.Timetable.id.desc())
            ).all()
            return [self._meta(r) for r in rows]

    def delete(self, timetable_id: int) -> None:
        with self._session_factory() as session:
            session.execute(
                sa_delete(models.ScenarioChangeRow).where(
                    models.ScenarioChangeRow.timetable_id == timetable_id
                )
            )
            session.execute(
                sa_delete(models.Assignment).where(
                    models.Assignment.timetable_id == timetable_id
                )
            )
            session.execute(sa_delete(models.Timetable).where(models.Timetable.id == timetable_id))
            session.commit()

    def set_observacoes(self, timetable_id: int, observacoes: str | None) -> None:
        with self._session_factory() as session:
            row = session.get(models.Timetable, timetable_id)
            if row is None:
                raise LookupError(f"Versão {timetable_id} não encontrada.")
            row.observacoes = observacoes
            session.commit()

    def replace_assignments(
        self,
        timetable_id: int,
        timetable: Timetable,
        *,
        hard_violations: int | None = None,
        soft_penalty: float | None = None,
        placed: int | None = None,
        total_events: int | None = None,
    ) -> None:
        with self._session_factory() as session:
            row = session.get(models.Timetable, timetable_id)
            if row is None:
                raise LookupError(f"Versão {timetable_id} não encontrada.")
            session.execute(
                sa_delete(models.Assignment).where(
                    models.Assignment.timetable_id == timetable_id
                )
            )
            for a in timetable.assignments:
                session.add(
                    models.Assignment(
                        timetable_id=timetable_id,
                        event_id=a.event_id,
                        room_id=a.room_id,
                        day_of_week=int(a.slot.day),
                        start_time=a.slot.start,
                        end_time=a.slot.end,
                    )
                )
            row.hard_violations = hard_violations
            row.soft_penalty = soft_penalty
            row.placed = placed
            row.total_events = total_events
            session.commit()

    def add_change(self, timetable_id: int, change: ScenarioChange) -> int:
        with self._session_factory() as session:
            row = models.ScenarioChangeRow(
                timetable_id=timetable_id,
                kind=change.kind,
                target_code=change.target,
                day_of_week=int(change.day),
                start_time=change.start,
                end_time=change.end,
            )
            session.add(row)
            session.flush()
            change_id = row.id
            session.commit()
            return change_id

    def list_changes(self, timetable_id: int) -> list[StoredChange]:
        with self._session_factory() as session:
            rows = session.scalars(
                select(models.ScenarioChangeRow)
                .where(models.ScenarioChangeRow.timetable_id == timetable_id)
                .order_by(models.ScenarioChangeRow.id)
            ).all()
            return [
                StoredChange(
                    id=r.id,
                    change=ScenarioChange(
                        kind=r.kind,
                        target=r.target_code,
                        day=Day(r.day_of_week),
                        start=r.start_time,
                        end=r.end_time,
                    ),
                )
                for r in rows
            ]

    def delete_change(self, change_id: int) -> None:
        with self._session_factory() as session:
            session.execute(
                sa_delete(models.ScenarioChangeRow).where(
                    models.ScenarioChangeRow.id == change_id
                )
            )
            session.commit()

    def _meta(self, row: models.Timetable) -> VersionMeta:
        return VersionMeta(
            id=row.id,
            problem_id=row.problem_id,
            parent_id=row.parent_id,
            name=row.name,
            kind=row.kind,
            created_at=row.created_at,
            hard_violations=row.hard_violations,
            soft_penalty=row.soft_penalty,
            placed=row.placed,
            total_events=row.total_events,
            observacoes=row.observacoes,
        )
