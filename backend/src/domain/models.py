from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Iterable, Mapping


class RSVP(str, Enum):
    CONFIRMED = "confirmed"
    DECLINED = "declined"
    PENDING = "pending"


class GuestType(str, Enum):
    ELDERLY = "elderly"
    ADULT = "adult"
    CHILD = "child"


@dataclass(frozen=True)
class Table:
    table_id: str
    capacity: int
    position_x: float
    position_z: float
    warmth_score: int
    near_door: bool
    accessible: bool
    accessible_route: bool = True
    emergency_route_access: bool = True

    def __post_init__(self) -> None:
        if not self.table_id.strip():
            raise ValueError("table_id cannot be empty")
        if self.capacity < 0:
            raise ValueError(f"table {self.table_id}: capacity cannot be negative")
        if not 0 <= self.warmth_score <= 10:
            raise ValueError(f"table {self.table_id}: warmth_score must be between 0 and 10")
        if not isinstance(self.accessible_route, bool) or not isinstance(
            self.emergency_route_access, bool
        ):
            raise ValueError(f"table {self.table_id}: route flags must be boolean")

    @property
    def feasible_for_accessible_guests(self) -> bool:
        return self.accessible and self.accessible_route and self.emergency_route_access


@dataclass(frozen=True)
class Guest:
    guest_id: str
    name: str
    family_id: str
    rsvp: RSVP
    guest_type: GuestType
    guardian_id: str | None = None
    accessibility_required: bool = False
    friend_group: str | None = None
    keep_apart_group: str | None = None
    seating_preference: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "guest_id", self.guest_id.strip())
        object.__setattr__(self, "name", self.name.strip())
        object.__setattr__(self, "family_id", self.family_id.strip())
        rsvp_value = self.rsvp.value if isinstance(self.rsvp, RSVP) else str(self.rsvp).strip().lower()
        guest_type_value = (
            self.guest_type.value
            if isinstance(self.guest_type, GuestType)
            else str(self.guest_type).strip().lower()
        )
        object.__setattr__(self, "rsvp", RSVP(rsvp_value))
        object.__setattr__(self, "guest_type", GuestType(guest_type_value))

        if not self.guest_id:
            raise ValueError("guest_id cannot be empty")
        if not self.name:
            raise ValueError(f"guest {self.guest_id}: name cannot be empty")
        if not self.family_id:
            raise ValueError(f"guest {self.guest_id}: family_id cannot be empty")
        if self.guest_type is GuestType.CHILD and not self.guardian_id:
            # A child without a guardian is allowed: it simply has no supervision constraint.
            object.__setattr__(self, "guardian_id", None)
        if self.guardian_id:
            object.__setattr__(self, "guardian_id", self.guardian_id.strip() or None)
        for key in ("friend_group", "keep_apart_group", "seating_preference"):
            value = getattr(self, key)
            if value is not None:
                value = str(value).strip()
                object.__setattr__(self, key, value or None)

    @property
    def requires_seat(self) -> bool:
        return self.rsvp is RSVP.CONFIRMED

    @property
    def is_child_with_guardian(self) -> bool:
        return self.guest_type is GuestType.CHILD and bool(self.guardian_id)


@dataclass(frozen=True)
class Assignment:
    guest_id: str
    table_id: str
    reason: str = ""


@dataclass(frozen=True)
class ConstraintResult:
    code: str
    ok: bool
    message: str
    affected: tuple[str, ...] = ()
    details: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class SoftScoreResult:
    score: float
    subscores: Mapping[str, float]
    unmet_preferences: tuple[str, ...] = ()
    max_score: float = 100.0


@dataclass(frozen=True)
class ValidationReport:
    valid: bool
    hard_results: tuple[ConstraintResult, ...]
    violations: tuple[ConstraintResult, ...]
    soft: SoftScoreResult
    hard_violation_count: int


@dataclass(frozen=True)
class ProposedMove:
    guest_ids: tuple[str, ...]
    to_table_id: str
    from_table_id: str | None = None
    swap_with_guest_ids: tuple[str, ...] = ()

    @property
    def is_swap(self) -> bool:
        return bool(self.swap_with_guest_ids)


@dataclass(frozen=True)
class PlanContext:
    guests: tuple[Guest, ...]
    tables: tuple[Table, ...]
    assignments: Mapping[str, str]

    def with_assignments(self, assignments: Mapping[str, str]) -> "PlanContext":
        return PlanContext(self.guests, self.tables, dict(assignments))

    def guest_by_id(self, guest_id: str) -> Guest | None:
        return next((guest for guest in self.guests if guest.guest_id == guest_id), None)

    def table_by_id(self, table_id: str) -> Table | None:
        return next((table for table in self.tables if table.table_id == table_id), None)

    def confirmed_guests(self) -> tuple[Guest, ...]:
        return tuple(guest for guest in self.guests if guest.requires_seat)


@dataclass(frozen=True)
class Venue:
    venue_id: str
    name: str
    tables: tuple[Table, ...]
    description: str = ""


@dataclass
class Plan:
    plan_id: str
    guests: tuple[Guest, ...]
    tables: tuple[Table, ...]
    assignments: dict[str, str]
    explanations: dict[str, str] = field(default_factory=dict)
    version: int = 1
    previous_plan_id: str | None = None

    def to_context(self) -> PlanContext:
        return PlanContext(self.guests, self.tables, dict(self.assignments))


def build_context(
    guests: Iterable[Guest],
    tables: Iterable[Table],
    assignments: Mapping[str, str] | None = None,
) -> PlanContext:
    return PlanContext(tuple(guests), tuple(tables), dict(assignments or {}))
