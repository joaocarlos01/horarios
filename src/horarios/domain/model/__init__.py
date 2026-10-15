"""Modelo de domínio do UCTP: entidades e value objects.

Núcleo independente de tecnologia. Importável como ``from horarios.domain.model import ...``.
"""

from horarios.domain.model.courses import Course, Event, TeachingBlock
from horarios.domain.model.problem import Problem
from horarios.domain.model.resources import Instructor, Room, StudentGroup
from horarios.domain.model.time import Day, ProgrammeOnlineDay, ShiftWindow, TimeSlot
from horarios.domain.model.timetable import Assignment, Timetable

__all__ = [
    "Assignment",
    "Course",
    "Day",
    "Event",
    "Instructor",
    "Problem",
    "ProgrammeOnlineDay",
    "Room",
    "ShiftWindow",
    "StudentGroup",
    "TeachingBlock",
    "TimeSlot",
    "Timetable",
]
