"""Testes das restrições hard (H1–H5) sobre instâncias mínimas."""

from __future__ import annotations

from datetime import time

from horarios.domain.constraints import (
    InstructorUnavailable,
    NoGroupClash,
    NoInstructorClash,
    NoRoomClash,
    RoomCapacity,
)
from horarios.domain.model import (
    Assignment,
    Course,
    Day,
    Event,
    Instructor,
    Problem,
    Room,
    StudentGroup,
    TimeSlot,
    Timetable,
)

MON_9 = TimeSlot(day=Day.MONDAY, start=time(9, 0), end=time(10, 30))
MON_10 = TimeSlot(day=Day.MONDAY, start=time(10, 0), end=time(11, 0))
MON_11 = TimeSlot(day=Day.MONDAY, start=time(11, 0), end=time(12, 0))


def make_problem(
    *,
    rooms: tuple[Room, ...],
    instructors: tuple[Instructor, ...],
    groups: tuple[StudentGroup, ...],
    courses: tuple[Course, ...],
    events: tuple[Event, ...],
) -> Problem:
    return Problem(
        rooms=rooms,
        instructors=instructors,
        groups=groups,
        courses=courses,
        events=events,
    )


def test_instructor_clash_detected() -> None:
    problem = make_problem(
        rooms=(Room(id="r1", name="A", capacity=30), Room(id="r2", name="B", capacity=30)),
        instructors=(Instructor(id="i1", name="Ana"),),
        groups=(
            StudentGroup(id="g1", name="T1", size=20),
            StudentGroup(id="g2", name="T2", size=20),
        ),
        courses=(
            Course(id="c1", name="C1", programme="P", instructor_id="i1", group_ids=("g1",)),
            Course(id="c2", name="C2", programme="P", instructor_id="i1", group_ids=("g2",)),
        ),
        events=(Event(id="e1", course_id="c1"), Event(id="e2", course_id="c2")),
    )
    tt = Timetable(
        assignments=(
            Assignment(event_id="e1", slot=MON_9, room_id="r1"),
            Assignment(event_id="e2", slot=MON_10, room_id="r2"),
        )
    )
    assert len(NoInstructorClash().evaluate(tt, problem)) == 1


def test_group_clash_detected() -> None:
    problem = make_problem(
        rooms=(Room(id="r1", name="A", capacity=30), Room(id="r2", name="B", capacity=30)),
        instructors=(Instructor(id="i1", name="Ana"), Instructor(id="i2", name="Rui")),
        groups=(StudentGroup(id="g1", name="T1", size=20),),
        courses=(
            Course(id="c1", name="C1", programme="P", instructor_id="i1", group_ids=("g1",)),
            Course(id="c2", name="C2", programme="P", instructor_id="i2", group_ids=("g1",)),
        ),
        events=(Event(id="e1", course_id="c1"), Event(id="e2", course_id="c2")),
    )
    tt = Timetable(
        assignments=(
            Assignment(event_id="e1", slot=MON_9, room_id="r1"),
            Assignment(event_id="e2", slot=MON_10, room_id="r2"),
        )
    )
    assert len(NoGroupClash().evaluate(tt, problem)) == 1


def test_room_clash_detected_but_virtual_room_ignored() -> None:
    problem = make_problem(
        rooms=(
            Room(id="r1", name="A", capacity=30),
            Room(id="teams", name="Teams", capacity=999, is_virtual=True),
        ),
        instructors=(Instructor(id="i1", name="Ana"), Instructor(id="i2", name="Rui")),
        groups=(
            StudentGroup(id="g1", name="T1", size=20),
            StudentGroup(id="g2", name="T2", size=20),
        ),
        courses=(
            Course(id="c1", name="C1", programme="P", instructor_id="i1", group_ids=("g1",)),
            Course(id="c2", name="C2", programme="P", instructor_id="i2", group_ids=("g2",)),
        ),
        events=(Event(id="e1", course_id="c1"), Event(id="e2", course_id="c2")),
    )
    # Mesma sala física, slots sobrepostos -> 1 violação.
    physical = Timetable(
        assignments=(
            Assignment(event_id="e1", slot=MON_9, room_id="r1"),
            Assignment(event_id="e2", slot=MON_10, room_id="r1"),
        )
    )
    assert len(NoRoomClash().evaluate(physical, problem)) == 1
    # Mesma sala virtual -> sem violação.
    virtual = Timetable(
        assignments=(
            Assignment(event_id="e1", slot=MON_9, room_id="teams"),
            Assignment(event_id="e2", slot=MON_10, room_id="teams"),
        )
    )
    assert NoRoomClash().evaluate(virtual, problem) == []


def test_room_capacity_violation() -> None:
    problem = make_problem(
        rooms=(Room(id="small", name="P", capacity=10),),
        instructors=(Instructor(id="i1", name="Ana"),),
        groups=(StudentGroup(id="g1", name="T1", size=25),),
        courses=(Course(id="c1", name="C1", programme="P", instructor_id="i1", group_ids=("g1",)),),
        events=(Event(id="e1", course_id="c1"),),
    )
    tt = Timetable(assignments=(Assignment(event_id="e1", slot=MON_9, room_id="small"),))
    assert len(RoomCapacity().evaluate(tt, problem)) == 1


def test_instructor_unavailability_violation() -> None:
    problem = make_problem(
        rooms=(Room(id="r1", name="A", capacity=30),),
        instructors=(Instructor(id="i1", name="Ana", unavailability=frozenset({MON_9})),),
        groups=(StudentGroup(id="g1", name="T1", size=20),),
        courses=(Course(id="c1", name="C1", programme="P", instructor_id="i1", group_ids=("g1",)),),
        events=(Event(id="e1", course_id="c1"),),
    )
    tt = Timetable(assignments=(Assignment(event_id="e1", slot=MON_9, room_id="r1"),))
    assert len(InstructorUnavailable().evaluate(tt, problem)) == 1


def test_feasible_timetable_has_no_violations() -> None:
    problem = make_problem(
        rooms=(Room(id="r1", name="A", capacity=30), Room(id="r2", name="B", capacity=30)),
        instructors=(Instructor(id="i1", name="Ana"), Instructor(id="i2", name="Rui")),
        groups=(
            StudentGroup(id="g1", name="T1", size=20),
            StudentGroup(id="g2", name="T2", size=20),
        ),
        courses=(
            Course(id="c1", name="C1", programme="P", instructor_id="i1", group_ids=("g1",)),
            Course(id="c2", name="C2", programme="P", instructor_id="i2", group_ids=("g2",)),
        ),
        events=(Event(id="e1", course_id="c1"), Event(id="e2", course_id="c2")),
    )
    tt = Timetable(
        assignments=(
            Assignment(event_id="e1", slot=MON_9, room_id="r1"),
            Assignment(event_id="e2", slot=MON_11, room_id="r2"),
        )
    )
    for constraint in (
        NoInstructorClash(),
        NoGroupClash(),
        NoRoomClash(),
        RoomCapacity(),
        InstructorUnavailable(),
    ):
        assert constraint.evaluate(tt, problem) == []
