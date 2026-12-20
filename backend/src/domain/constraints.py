"""Single source of truth for ShaadiSense seating constraints.

Every hard and soft rule is evaluated here. The optimiser, independent validator,
and manual-move validation all call these functions so behaviour cannot drift.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from math import ceil
from typing import Callable, Iterable, Mapping

from .models import ConstraintResult, Guest, GuestType, PlanContext, ProposedMove, SoftScoreResult, Table

SUPPORTED_PREFERENCES = {
    "warm",
    "warm_table",
    "away_from_door",
    "accessible",
    "with_family",
    "with_friends",
}

WEIGHTS = {
    "elderly_warmth": 24.0,
    "family_grouping": 20.0,
    "friend_grouping": 12.0,
    "relationship_proximity": 10.0,
    "warmth_fairness": 12.0,
    "preference_satisfaction": 14.0,
    "stability": 8.0,
}

# Normalisation note: each subscore is capped to [0, 1] before weights (which
# sum to 100) are applied, so score = sum(weight_i * subscore_i).


def parse_preference_tokens(value: str | None) -> tuple[str, ...]:
    """Parse free-text seating preferences into normalised tokens.

    Accepted separators: comma, semicolon, pipe. Examples: ``warm; with_family``,
    ``accessible, away_from_door``, ``table:T09``.
    """

    if not value:
        return ()
    normalised = value.replace("|", ",").replace(";", ",")
    tokens: list[str] = []
    for raw in normalised.split(","):
        token = raw.strip().lower().replace("-", "_").replace(" ", "_")
        while "__" in token:
            token = token.replace("__", "_")
        if token:
            tokens.append(token)
    return tuple(dict.fromkeys(tokens))


def _ok(code: str, message: str, *, affected: Iterable[str] = ()) -> ConstraintResult:
    return ConstraintResult(code=code, ok=True, message=message, affected=tuple(affected))


def _violation(
    code: str,
    message: str,
    *,
    affected: Iterable[str] = (),
    details: dict[str, object] | None = None,
) -> ConstraintResult:
    return ConstraintResult(
        code=code,
        ok=False,
        message=message,
        affected=tuple(affected),
        details=details or {},
    )


# ---------------------------------------------------------------------------
# Hard constraints
# ---------------------------------------------------------------------------


def evaluate_assignment_references(ctx: PlanContext) -> ConstraintResult:
    """Assignments must reference known guests and known tables."""

    guest_ids = {guest.guest_id for guest in ctx.guests}
    table_ids = {table.table_id for table in ctx.tables}

    unknown_guests = [guest_id for guest_id in ctx.assignments if guest_id not in guest_ids]
    unknown_tables = [
        (guest_id, table_id)
        for guest_id, table_id in ctx.assignments.items()
        if table_id and table_id not in table_ids
    ]

    if unknown_guests or unknown_tables:
        parts: list[str] = []
        if unknown_guests:
            parts.append(f"unknown guest IDs: {', '.join(sorted(unknown_guests))}")
        if unknown_tables:
            pairs = ", ".join(f"{guest_id} -> {table_id}" for guest_id, table_id in sorted(unknown_tables))
            parts.append(f"unknown table IDs: {pairs}")
        return _violation(
            "assignment_reference",
            f"Assignment references invalid data ({'; '.join(parts)}).",
            affected=tuple(unknown_guests),
            details={"unknown_guests": unknown_guests, "unknown_tables": unknown_tables},
        )

    return _ok("assignment_reference", "All assignments reference known guests and tables.")


def evaluate_unique_assignment(ctx: PlanContext) -> ConstraintResult:
    """Every confirmed guest requiring a seat must be assigned exactly once."""

    missing = [
        guest.guest_id
        for guest in ctx.confirmed_guests()
        if not ctx.assignments.get(guest.guest_id)
    ]
    if missing:
        return _violation(
            "unique_assignment",
            f"Confirmed guests are missing a table assignment: {', '.join(missing)}.",
            affected=tuple(missing),
            details={"missing_guest_ids": missing},
        )
    return _ok("unique_assignment", "Every confirmed guest has exactly one table assignment.")


def evaluate_rsvp_eligibility(ctx: PlanContext) -> ConstraintResult:
    """Only confirmed guests may occupy seats."""

    guest_map = {guest.guest_id: guest for guest in ctx.guests}
    ineligible = [
        (guest_id, table_id)
        for guest_id, table_id in ctx.assignments.items()
        if guest_id in guest_map and not guest_map[guest_id].requires_seat
    ]
    if ineligible:
        names = ", ".join(f"{guest_map[guest_id].name} ({guest_id})" for guest_id, _ in ineligible)
        return _violation(
            "rsvp_eligibility",
            f"Declined or pending guests occupy seats: {names}.",
            affected=tuple(guest_id for guest_id, _ in ineligible),
            details={"ineligible_assignments": ineligible},
        )
    return _ok("rsvp_eligibility", "Only confirmed guests occupy seats.")


def evaluate_table_capacity(ctx: PlanContext) -> ConstraintResult:
    """No table may exceed its capacity."""

    table_ids = {table.table_id for table in ctx.tables}
    by_table: dict[str, list[str]] = defaultdict(list)
    for guest_id, table_id in ctx.assignments.items():
        if table_id in table_ids:
            by_table[table_id].append(guest_id)

    breaches = [
        (table, len(by_table[table.table_id]))
        for table in ctx.tables
        if len(by_table[table.table_id]) > table.capacity
    ]
    if breaches:
        messages = [
            f"{table.table_id} has {count}/{table.capacity} guests" for table, count in breaches
        ]
        affected = tuple(
            guest_id
            for table, _ in breaches
            for guest_id in by_table[table.table_id]
        )
        return _violation(
            "table_capacity",
            f"Table capacity exceeded: {'; '.join(messages)}.",
            affected=affected,
            details={
                "breaches": [
                    {"table_id": table.table_id, "count": count, "capacity": table.capacity}
                    for table, count in breaches
                ]
            },
        )
    return _ok("table_capacity", "All tables are within capacity.")


def evaluate_accessibility(ctx: PlanContext) -> ConstraintResult:
    """Accessible guests require a compatible table with feasible access routes."""

    table_map = {table.table_id: table for table in ctx.tables}
    failures: list[Guest] = []
    route_failures: list[str] = []
    for guest in ctx.confirmed_guests():
        if not guest.accessibility_required:
            continue
        table = table_map.get(ctx.assignments.get(guest.guest_id, ""))
        if table is None or not table.accessible:
            failures.append(guest)
        elif not table.feasible_for_accessible_guests:
            route_failures.append(f"{guest.name} ({guest.guest_id}) at {table.table_id}")

    if failures or route_failures:
        parts: list[str] = []
        if failures:
            parts.append(
                "not at accessible tables: "
                + ", ".join(f"{guest.name} ({guest.guest_id})" for guest in failures)
            )
        if route_failures:
            parts.append("at tables without feasible access routes: " + ", ".join(route_failures))
        affected = tuple(
            guest.guest_id for guest in failures
        ) + tuple(
            guest.guest_id
            for guest in ctx.confirmed_guests()
            if guest.accessibility_required
            and ctx.assignments.get(guest.guest_id, "") in {
                item.table_id
                for item in table_map.values()
                if not item.feasible_for_accessible_guests
            }
        )
        return _violation(
            "accessibility",
            "Accessibility requirements are not satisfied (" + "; ".join(parts) + ").",
            affected=tuple(dict.fromkeys(affected)),
            details={
                "failed_guest_ids": tuple(guest.guest_id for guest in failures),
                "route_failures": tuple(route_failures),
            },
        )
    return _ok("accessibility", "All accessibility and route requirements are satisfied.")


def evaluate_venue_feasibility(ctx: PlanContext) -> ConstraintResult:
    """Every occupied table must have a usable emergency route."""

    table_map = {table.table_id: table for table in ctx.tables}
    blocked = [
        table_id
        for table_id in dict.fromkeys(ctx.assignments.values())
        if table_id and table_id in table_map and not table_map[table_id].emergency_route_access
    ]
    if blocked:
        return _violation(
            "venue_feasibility",
            f"Occupied tables lack a feasible emergency route: {', '.join(sorted(blocked))}.",
            affected=tuple(
                guest_id
                for guest_id, table_id in ctx.assignments.items()
                if table_id in blocked
            ),
            details={"blocked_table_ids": tuple(blocked)},
        )
    return _ok("venue_feasibility", "All occupied tables have feasible emergency routes.")


def evaluate_keep_apart(ctx: PlanContext) -> ConstraintResult:
    """Guests in the same keep-apart group must not share a table."""

    groups: dict[str, list[Guest]] = defaultdict(list)
    for guest in ctx.confirmed_guests():
        if guest.keep_apart_group:
            groups[guest.keep_apart_group].append(guest)

    conflicts: list[tuple[str, str, tuple[str, ...]]] = []
    for group in sorted(groups):
        by_table: dict[str, list[Guest]] = defaultdict(list)
        for guest in groups[group]:
            table_id = ctx.assignments.get(guest.guest_id)
            if table_id:
                by_table[table_id].append(guest)
        for table_id in sorted(by_table):
            members = by_table[table_id]
            if len(members) > 1:
                names = " and ".join(guest.name for guest in members)
                conflicts.append(
                    (
                        group,
                        table_id,
                        tuple(guest.guest_id for guest in members),
                    )
                )

    if conflicts:
        messages = [
            f"group {group}: {table_id} contains {', '.join(members)}"
            for group, table_id, members in conflicts
        ]
        affected = tuple(
            dict.fromkeys(guest_id for _, _, members in conflicts for guest_id in members)
        )
        return _violation(
            "keep_apart",
            f"Keep-apart guests must sit at separate tables ({'; '.join(messages)}).",
            affected=affected,
            details={
                "conflicts": [
                    {"group": group, "table_id": table_id, "guest_ids": members}
                    for group, table_id, members in conflicts
                ]
            },
        )
    return _ok("keep_apart", "All keep-apart relationships are satisfied.")


def evaluate_child_guardian(ctx: PlanContext) -> ConstraintResult:
    """Children requiring supervision must share their guardian's table."""

    guest_map = {guest.guest_id: guest for guest in ctx.guests}
    failures: list[str] = []
    for child in ctx.confirmed_guests():
        if not child.is_child_with_guardian:
            continue
        guardian = guest_map.get(child.guardian_id or "")
        child_table = ctx.assignments.get(child.guest_id)
        guardian_table = ctx.assignments.get(child.guardian_id or "")
        if guardian is None or not guardian.requires_seat or not guardian_table:
            failures.append(
                f"{child.name} ({child.guest_id}) has no seated guardian ({child.guardian_id})"
            )
        elif not child_table or child_table != guardian_table:
            failures.append(
                f"{child.name} ({child.guest_id}) is at {child_table or 'no table'} "
                f"but guardian {guardian.name} is at {guardian_table}"
            )

    if failures:
        affected = tuple(
            guest.guest_id
            for guest in ctx.confirmed_guests()
            if guest.is_child_with_guardian
            and (
                not ctx.assignments.get(guest.guest_id)
                or ctx.assignments.get(guest.guest_id)
                != ctx.assignments.get(guest.guardian_id or "")
            )
        )
        return _violation(
            "child_guardian",
            f"Invalid child/guardian placement: {'; '.join(failures)}.",
            affected=affected,
            details={"failures": tuple(failures)},
        )
    return _ok("child_guardian", "All children requiring supervision sit with their guardian.")


HARD_CONSTRAINTS: tuple[Callable[[PlanContext], ConstraintResult], ...] = (
    evaluate_assignment_references,
    evaluate_unique_assignment,
    evaluate_rsvp_eligibility,
    evaluate_table_capacity,
    evaluate_accessibility,
    evaluate_venue_feasibility,
    evaluate_keep_apart,
    evaluate_child_guardian,
)


def validate_hard(ctx: PlanContext) -> tuple[ConstraintResult, ...]:
    """Run every hard constraint independently and return all results."""

    return tuple(rule(ctx) for rule in HARD_CONSTRAINTS)


# During greedy construction not every confirmed guest is seated yet, so
# `unique_assignment` cannot pass. These rules still use the same evaluators as
# full validation and are safe to run against a partial context containing only
# the guests placed so far.
PARTIAL_HARD_CONSTRAINTS: tuple[Callable[[PlanContext], ConstraintResult], ...] = (
    evaluate_assignment_references,
    evaluate_rsvp_eligibility,
    evaluate_table_capacity,
    evaluate_accessibility,
    evaluate_venue_feasibility,
    evaluate_keep_apart,
    evaluate_child_guardian,
)


def validate_partial(ctx: PlanContext) -> tuple[ConstraintResult, ...]:
    """Validate a partially built plan using the shared hard rules."""

    return tuple(rule(ctx) for rule in PARTIAL_HARD_CONSTRAINTS)


def hard_violations(ctx: PlanContext) -> tuple[ConstraintResult, ...]:
    return tuple(result for result in validate_hard(ctx) if not result.ok)


# ---------------------------------------------------------------------------
# Soft constraints / scoring
# ---------------------------------------------------------------------------


def _score_elderly_warmth(ctx: PlanContext) -> tuple[float, tuple[str, ...]]:
    elderly = [guest for guest in ctx.confirmed_guests() if guest.guest_type is GuestType.ELDERLY]
    if not elderly:
        return 1.0, ()
    table_map = {table.table_id: table for table in ctx.tables}
    scores: list[float] = []
    unmet: list[str] = []
    for guest in elderly:
        table = table_map.get(ctx.assignments.get(guest.guest_id, ""))
        if table is None:
            scores.append(0.0)
            unmet.append(f"{guest.name} has no table, so warmth preference is unmet")
            continue
        value = table.warmth_score / 10.0
        if table.near_door:
            value -= 0.15
            unmet.append(f"{guest.name} is near a door at {table.table_id}; a warmer table is preferred")
        scores.append(max(0.0, min(1.0, value)))
    return sum(scores) / len(scores), tuple(unmet)


def _score_group_cohesion(
    ctx: PlanContext, *, attribute: str, label: str
) -> tuple[float, tuple[str, ...]]:
    groups: dict[str, list[Guest]] = defaultdict(list)
    for guest in ctx.confirmed_guests():
        value = getattr(guest, attribute)
        if value:
            groups[value].append(guest)

    multi_groups = {key: members for key, members in groups.items() if len(members) > 1}
    if not multi_groups:
        return 1.0, ()

    scores: list[float] = []
    unmet: list[str] = []
    for key in sorted(multi_groups):
        members = multi_groups[key]
        tables = [
            ctx.assignments[guest.guest_id]
            for guest in members
            if ctx.assignments.get(guest.guest_id)
        ]
        if not tables:
            scores.append(0.0)
            unmet.append(f"{label} {key} has no assigned members")
            continue
        largest = max(Counter(tables).values())
        score = (largest - 1) / (len(members) - 1)
        scores.append(score)
        if score < 1.0:
            unmet.append(
                f"{label} {key} could not be fully grouped "
                f"({largest} of {len(members)} confirmed guests share the largest table)"
            )
    return sum(scores) / len(scores), tuple(unmet)


def _score_warmth_fairness(ctx: PlanContext) -> tuple[float, tuple[str, ...]]:
    confirmed = ctx.confirmed_guests()
    table_ids = {
        table.table_id for table in ctx.tables if table.emergency_route_access
    }
    used = {table_id for table_id in ctx.assignments.values() if table_id in table_ids}
    if not used:
        return 1.0, ()

    used_tables = [table for table in ctx.tables if table.table_id in used]
    top_count = max(1, ceil(len(used_tables) * 0.25))
    top_tables = sorted(
        used_tables,
        key=lambda table: (-table.warmth_score, table.table_id),
    )[:top_count]
    top_ids = {table.table_id for table in top_tables}

    all_families = {guest.family_id for guest in confirmed}
    warm_families = {
        guest.family_id
        for guest in confirmed
        if ctx.assignments.get(guest.guest_id) in top_ids
    }
    denominator = min(top_count, len(all_families)) or 1
    score = min(1.0, len(warm_families) / denominator)
    unmet: tuple[str, ...] = ()
    if score < 1.0:
        unmet = (
            f"Warm tables are concentrated in {len(warm_families)} of {denominator} "
            "possible family groups; warmer seating could be distributed more fairly",
        )
    return score, unmet


def _preference_is_satisfied(
    ctx: PlanContext, guest: Guest, token: str, table: Table | None
) -> bool:
    table_map = {candidate.table_id: candidate for candidate in ctx.tables}
    assigned_table = table

    if token in {"warm", "warm_table"}:
        return bool(assigned_table and assigned_table.warmth_score >= 7 and not assigned_table.near_door)
    if token == "away_from_door":
        return bool(assigned_table and not assigned_table.near_door)
    if token == "accessible":
        return bool(assigned_table and assigned_table.accessible)
    if token == "with_family":
        return any(
            other.guest_id != guest.guest_id
            and other.family_id == guest.family_id
            and ctx.assignments.get(other.guest_id) == ctx.assignments.get(guest.guest_id)
            for other in ctx.confirmed_guests()
        )
    if token == "with_friends":
        return bool(
            guest.friend_group
            and any(
                other.guest_id != guest.guest_id
                and other.friend_group == guest.friend_group
                and ctx.assignments.get(other.guest_id) == ctx.assignments.get(guest.guest_id)
                for other in ctx.confirmed_guests()
            )
        )
    if token.startswith("table:"):
        requested = token.split(":", 1)[1].upper()
        return bool(assigned_table and assigned_table.table_id == requested)
    return False


def is_preference_satisfied(
    ctx: PlanContext, guest: Guest, token: str, table: Table | None = None
) -> bool:
    """Public helper so explanations and scoring agree on preference meaning."""

    if table is None:
        table_map = {candidate.table_id: candidate for candidate in ctx.tables}
        table = table_map.get(ctx.assignments.get(guest.guest_id, ""))
    return _preference_is_satisfied(ctx, guest, token, table)


def _score_preferences(ctx: PlanContext) -> tuple[float, tuple[str, ...]]:
    table_map = {table.table_id: table for table in ctx.tables}
    satisfied = 0
    total = 0
    unmet: list[str] = []

    for guest in ctx.confirmed_guests():
        tokens = parse_preference_tokens(guest.seating_preference)
        if not tokens:
            continue
        table = table_map.get(ctx.assignments.get(guest.guest_id, ""))
        for token in tokens:
            total += 1
            supported = token in SUPPORTED_PREFERENCES or token.startswith("table:")
            if not supported:
                unmet.append(f"{guest.name}: unsupported preference '{token}'")
                continue
            if _preference_is_satisfied(ctx, guest, token, table):
                satisfied += 1
            else:
                unmet.append(f"{guest.name}: preference '{token}' was not satisfied")

    return (satisfied / total if total else 1.0), tuple(unmet)


def _score_relationship_proximity(ctx: PlanContext) -> tuple[float, tuple[str, ...]]:
    """Fraction of family "with_family"/friend "with_friends" tokens upheld."""

    satisfied = 0
    total = 0
    unmet: list[str] = []
    for guest in ctx.confirmed_guests():
        for token in parse_preference_tokens(guest.seating_preference):
            if token not in {"with_family", "with_friends"}:
                continue
            total += 1
            if is_preference_satisfied(ctx, guest, token):
                satisfied += 1
            else:
                unmet.append(f"{guest.name}: '{token}' relationship proximity was not satisfied")
    return (satisfied / total if total else 1.0), tuple(unmet)


def _score_stability(
    ctx: PlanContext, previous_assignments: Mapping[str, str] | None = None
) -> tuple[float, tuple[str, ...]]:
    """Fraction of previously seated confirmed guests who keep their table."""

    if not previous_assignments:
        return 1.0, ()
    retained = 0
    total = 0
    unmet: list[str] = []
    for guest in ctx.confirmed_guests():
        old_table = previous_assignments.get(guest.guest_id)
        if not old_table:
            continue
        total += 1
        if ctx.assignments.get(guest.guest_id) == old_table:
            retained += 1
        else:
            unmet.append(f"{guest.name} moved from {old_table}")
    return (retained / total if total else 1.0), tuple(unmet)


def score_soft_preferences(
    ctx: PlanContext, previous_assignments: Mapping[str, str] | None = None
) -> SoftScoreResult:
    """Score soft preferences on a normalised 0-100 scale.

    Formula: ``score = sum_i(weight_i * subscore_i)`` where every subscore is in
    ``[0, 1]`` and the weights sum to 100. Preference-satisfaction and cohesion scores
    are ratios of satisfied units to applicable units, so satisfaction is
    directly measurable and comparable between plans.
    """

    family_score, family_unmet = _score_group_cohesion(
        ctx, attribute="family_id", label="Family"
    )
    friend_score, friend_unmet = _score_group_cohesion(
        ctx, attribute="friend_group", label="Friend group"
    )
    warmth_score, warmth_unmet = _score_elderly_warmth(ctx)
    fairness_score, fairness_unmet = _score_warmth_fairness(ctx)
    preference_score, preference_unmet = _score_preferences(ctx)
    relationship_score, relationship_unmet = _score_relationship_proximity(ctx)
    stability_score, stability_unmet = _score_stability(ctx, previous_assignments)

    subscores = {
        "elderly_warmth": round(warmth_score, 4),
        "family_grouping": round(family_score, 4),
        "friend_grouping": round(friend_score, 4),
        "relationship_proximity": round(relationship_score, 4),
        "warmth_fairness": round(fairness_score, 4),
        "preference_satisfaction": round(preference_score, 4),
        "stability": round(stability_score, 4),
    }
    weighted = sum(WEIGHTS[key] * subscores[key] for key in WEIGHTS)
    unmet = tuple(
        dict.fromkeys(
            warmth_unmet
            + family_unmet
            + friend_unmet
            + fairness_unmet
            + preference_unmet
            + relationship_unmet
            + stability_unmet
        )
    )
    return SoftScoreResult(
        score=round(weighted, 2),
        subscores=subscores,
        unmet_preferences=unmet,
        max_score=100.0,
    )


# ---------------------------------------------------------------------------
# Proposed moves / single assignments
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MoveValidationResult:
    ok: bool
    proposed_context: PlanContext
    hard_results: tuple[ConstraintResult, ...]
    violations: tuple[ConstraintResult, ...]

    @property
    def message(self) -> str:
        if self.ok:
            return "Move satisfies all hard constraints."
        return next(violation.message for violation in self.violations)


def apply_move(ctx: PlanContext, move: ProposedMove) -> PlanContext:
    """Return a new context with the proposed move applied (never mutates input)."""

    assignments = dict(ctx.assignments)
    source_table = move.from_table_id
    if source_table is None and move.guest_ids:
        source_table = assignments.get(move.guest_ids[0])

    for guest_id in move.guest_ids:
        assignments[guest_id] = move.to_table_id

    if move.swap_with_guest_ids:
        if source_table is None:
            source_table = move.to_table_id
        for guest_id in move.swap_with_guest_ids:
            assignments[guest_id] = source_table

    return ctx.with_assignments(assignments)


def validate_move(ctx: PlanContext, move: ProposedMove) -> MoveValidationResult:
    """Validate a proposed move using the exact same hard rules as the full plan."""

    proposed = apply_move(ctx, move)
    results = validate_hard(proposed)
    violations = tuple(result for result in results if not result.ok)
    return MoveValidationResult(
        ok=not violations,
        proposed_context=proposed,
        hard_results=results,
        violations=violations,
    )


def validate_proposed_assignment(
    ctx: PlanContext, guest_id: str, table_id: str
) -> MoveValidationResult:
    """Validate one proposed guest-to-table assignment."""

    return validate_move(ctx, ProposedMove(guest_ids=(guest_id,), to_table_id=table_id))
