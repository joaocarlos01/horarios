"""Camada de restrições do domínio: base abstrata e catálogo de restrições."""

from horarios.domain.constraints.base import Constraint, Severity, Violation
from horarios.domain.constraints.hard import (
    ALL_HARD,
    InstructorUnavailable,
    NoGroupClash,
    NoInstructorClash,
    NoRoomClash,
    RoomCapacity,
)
from horarios.domain.constraints.soft import (
    ALL_SOFT,
    BalanceWorkload,
    InstructorPreference,
    MinimizeIdleGaps,
    RoomSuitability,
)

__all__ = [
    "ALL_HARD",
    "ALL_SOFT",
    "BalanceWorkload",
    "Constraint",
    "InstructorPreference",
    "InstructorUnavailable",
    "MinimizeIdleGaps",
    "NoGroupClash",
    "NoInstructorClash",
    "NoRoomClash",
    "RoomCapacity",
    "RoomSuitability",
    "Severity",
    "Violation",
]
