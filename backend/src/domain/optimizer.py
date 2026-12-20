"""Core seating optimiser: grouping -> priority greedy -> local search.

The optimiser is pure Python and independent of Three.js. Every hard decision
is checked with the shared constraint evaluators in `constraints.py`.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field, replace
from time import monotonic
from typing import Iterable, Mapping, Sequence

from .constraints import (
    hard_violations,
    parse_preference_tokens,
    score_soft_preferences,
    validate_move,
    validate_partial,
)
from .explainer import build_explanations
from .models import (
    ConstraintResult,
    Guest,
    GuestType,
    Plan,
    PlanContext,
    ProposedMove,
    SoftScoreResult,
    Table,
    ValidationReport,
    build_context,
)
from .validator import validate_plan


@dataclass(frozen=True)
class AssignmentUnit:
    unit_id: str
    guests: tuple[Guest, ...]
    kind: str
    priority: int

    @property
    def guest_ids(self) -> tuple[str, ...]:
        return tuple(guest.guest_id for guest in self.guests)

    @property
    def size(self) -> int:
        return len(self.guests)

    @property
    def requires_accessible(self) -> bool:
        return any(guest.accessibility_required for guest in self.guests)

    @property
    def has_elderly(self) -> bool:
        return any(guest.guest_type is GuestType.ELDERLY for guest in self.guests)

    @property
    def keep_apart_groups(self) -> frozenset[str]:
        return frozenset(
            guest.keep_apart_group for guest in self.guests if guest.keep_apart_group
        )

    @property
    def label(self) -> str:
        names = ", ".join(guest.name for guest in self.guests)
        return f"{self.unit_id} ({names})"


@dataclass(frozen=True)
class OptimizerConfig:
    local_search_time_budget_seconds: float = 3.0
    max_iterations: int = 10000
    min_score_improvement: float = 0.01
    enable_local_search: bool = True
    solver_time_limit_seconds: float = 8.0
    solver_workers: int = 8
    stability_weight: float = 0.0
    use_cpsat: bool = True
    use_soft_objective: bool = False


@dataclass
class OptimizationResult:
    success: bool
    plan: Plan | None = None
    validation: ValidationReport | None = None
    soft_score: SoftScoreResult | None = None
    explanations: dict[str, str] = field(default_factory=dict)
    violations: tuple[ConstraintResult, ...] = ()
    infeasibility_reason: str | None = None
    infeasibility_details: Mapping[str, object] = field(default_factory=dict)
    units: tuple[AssignmentUnit, ...] = ()
    stats: Mapping[str, object] = field(default_factory=dict)


def _remaining_capacity(table: Table, assignments: Mapping[str, str]) -> int:
    used = sum(1 for table_id in assignments.values() if table_id == table.table_id)
    return table.capacity - used


def _split_keep_apart(members: Sequence[Guest]) -> list[list[Guest]]:
    groups: list[list[Guest]] = []
    for guest in sorted(members, key=lambda candidate: candidate.guest_id):
        for group in groups:
            used_groups = {
                member.keep_apart_group for member in group if member.keep_apart_group
            }
            if not guest.keep_apart_group or guest.keep_apart_group not in used_groups:
                group.append(guest)
                break
        else:
            groups.append([guest])
    return groups


def _split_by_size(members: Sequence[Guest], max_size: int) -> list[tuple[Guest, ...]]:
    if max_size < 1:
        max_size = 1
    return [
        tuple(members[index : index + max_size])
        for index in range(0, len(members), max_size)
    ]


def _unit_priority(guests: Sequence[Guest], kind: str) -> int:
    if any(guest.accessibility_required for guest in guests):
        return 0
    if any(guest.keep_apart_group for guest in guests):
        return 1
    if kind == "guardian_bundle":
        return 2
    if any(guest.guest_type is GuestType.ELDERLY for guest in guests):
        return 3
    if len(guests) > 1:
        return 4
    return 5


def build_assignment_units(
    guests: Iterable[Guest], tables: Sequence[Table]
) -> tuple[AssignmentUnit, ...]:
    """Build mandatory bundles first, then splittable family units."""

    confirmed = tuple(guest for guest in guests if guest.requires_seat)
    guest_map = {guest.guest_id: guest for guest in confirmed}
    # Keep family units smaller than the largest table so late units are not
    # blocked by a lack of 12-seat tables. Family grouping is a soft preference.
    max_capacity = min(max((table.capacity for table in tables), default=1), 8)

    units: list[AssignmentUnit] = []
    placed: set[str] = set()

    guardian_children: dict[str, list[Guest]] = defaultdict(list)
    for child in confirmed:
        guardian_id = child.guardian_id
        if (
            child.is_child_with_guardian
            and guardian_id
            and guardian_id in guest_map
            and guest_map[guardian_id].requires_seat
        ):
            guardian_children[guardian_id].append(child)

    for guardian_id in sorted(guardian_children):
        guardian = guest_map[guardian_id]
        children = tuple(
            sorted(guardian_children[guardian_id], key=lambda guest: guest.guest_id)
        )
        members = (guardian, *children)
        units.append(
            AssignmentUnit(
                unit_id=f"U{len(units) + 1:03d}",
                guests=members,
                kind="guardian_bundle",
                priority=_unit_priority(members, "guardian_bundle"),
            )
        )
        placed.update(guest.guest_id for guest in members)

    remaining = [guest for guest in confirmed if guest.guest_id not in placed]

    # Wheelchair users are isolated into their own high-priority units unless
    # they are already part of a mandatory guardian bundle. This prevents a
    # large family unit from consuming accessible capacity it does not need.
    accessibility_guests = sorted(
        (guest for guest in remaining if guest.accessibility_required),
        key=lambda guest: guest.guest_id,
    )
    for guest in accessibility_guests:
        members = (guest,)
        units.append(
            AssignmentUnit(
                unit_id=f"U{len(units) + 1:03d}",
                guests=members,
                kind="individual",
                priority=_unit_priority(members, "individual"),
            )
        )
        placed.add(guest.guest_id)

    remaining = [guest for guest in remaining if guest.guest_id not in placed]
    by_family: dict[str, list[Guest]] = defaultdict(list)
    for guest in remaining:
        by_family[guest.family_id].append(guest)

    for family_id in sorted(by_family):
        for subgroup in _split_keep_apart(by_family[family_id]):
            for chunk in _split_by_size(subgroup, max_capacity):
                kind = "family" if len(chunk) > 1 else "individual"
                units.append(
                    AssignmentUnit(
                        unit_id=f"U{len(units) + 1:03d}",
                        guests=chunk,
                        kind=kind,
                        priority=_unit_priority(chunk, kind),
                    )
                )

    return tuple(units)


def _global_feasibility(
    guests: Sequence[Guest], tables: Sequence[Table]
) -> tuple[str | None, Mapping[str, object]]:
    confirmed = tuple(guest for guest in guests if guest.requires_seat)
    total_capacity = sum(table.capacity for table in tables)
    accessible_capacity = sum(table.capacity for table in tables if table.accessible)

    details: dict[str, object] = {
        "confirmed_guests": len(confirmed),
        "total_capacity": total_capacity,
        "accessible_guests": sum(guest.accessibility_required for guest in confirmed),
        "accessible_capacity": accessible_capacity,
        "table_count": len(tables),
    }

    if len(confirmed) > total_capacity:
        return (
            f"No valid seating arrangement exists: confirmed guests ({len(confirmed)}) "
            f"exceed total table capacity ({total_capacity}).",
            details,
        )

    if details["accessible_guests"] > accessible_capacity:  # type: ignore[operator]
        return (
            "No valid seating arrangement exists: the number of guests requiring "
            "accessible seating exceeds the available accessible capacity.",
            details,
        )

    guest_map = {guest.guest_id: guest for guest in confirmed}
    for child in confirmed:
        if not child.is_child_with_guardian:
            continue
        guardian = guest_map.get(child.guardian_id or "")
        if guardian is None or not guardian.requires_seat:
            return (
                f"No valid seating arrangement exists: child {child.name} ({child.guest_id}) "
                f"requires seated guardian {child.guardian_id}, who is not confirmed.",
                details,
            )

    keep_apart_sizes: dict[str, int] = defaultdict(int)
    for guest in confirmed:
        if guest.keep_apart_group:
            keep_apart_sizes[guest.keep_apart_group] += 1
    for group, size in sorted(keep_apart_sizes.items()):
        if size > len(tables):
            return (
                f"No valid seating arrangement exists: keep-apart group {group} has "
                f"{size} guests but only {len(tables)} tables are available.",
                details,
            )

    return None, details


def _candidate_tables(
    unit: AssignmentUnit, tables: Sequence[Table], assignments: Mapping[str, str]
) -> list[Table]:
    def sort_key(table: Table) -> tuple[int, int, str]:
        preference = -table.warmth_score if unit.has_elderly else 0
        # Prefer tables with more room so larger units are consolidated and
        # smaller tables remain available for late small units.
        fit = _remaining_capacity(table, assignments)
        return (preference, -fit, table.table_id)

    return sorted(tables, key=sort_key)


# Public wrappers shared with the stability-aware re-optimiser. Keeping these
# here means initial generation and repair use identical placement semantics.
def remaining_capacity(table: Table, assignments: Mapping[str, str]) -> int:
    return _remaining_capacity(table, assignments)


def candidate_tables(
    unit: AssignmentUnit, tables: Sequence[Table], assignments: Mapping[str, str]
) -> list[Table]:
    return _candidate_tables(unit, tables, assignments)


def check_global_feasibility(
    guests: Sequence[Guest], tables: Sequence[Table]
) -> tuple[str | None, Mapping[str, object]]:
    return _global_feasibility(guests, tables)


def _describe_unit_failure(
    unit: AssignmentUnit,
    failures: Sequence[tuple[Table, tuple[ConstraintResult, ...]]],
    tables: Sequence[Table],
    assignments: Mapping[str, str],
) -> tuple[str, Mapping[str, object]]:
    remaining_accessible = sum(
        _remaining_capacity(table, assignments) for table in tables if table.accessible
    )
    if unit.requires_accessible and remaining_accessible < unit.size:
        return (
            "No valid seating arrangement exists: the number of guests requiring "
            "accessible seating exceeds the available accessible capacity for this group.",
            {
                "unit": unit.label,
                "required_accessible_seats": unit.size,
                "remaining_accessible_seats": remaining_accessible,
            },
        )

    largest_remaining = max((_remaining_capacity(table, assignments) for table in tables), default=0)
    if largest_remaining < unit.size:
        return (
            f"No valid seating arrangement exists: {unit.label} needs {unit.size} seats "
            "but no table has enough remaining capacity.",
            {"unit": unit.label, "largest_remaining_capacity": largest_remaining},
        )

    codes = sorted({result.code for _, results in failures for result in results if not result.ok})
    messages = [result.message for _, results in failures for result in results if not result.ok]
    if "keep_apart" in codes:
        reason = (
            f"No valid seating arrangement exists: {unit.label} cannot be placed without "
            "violating a keep-apart relationship."
        )
    elif "child_guardian" in codes:
        reason = (
            f"No valid seating arrangement exists: {unit.label} cannot keep a child "
            "with the designated guardian."
        )
    else:
        reason = (
            f"No valid seating arrangement exists: {unit.label} has no compatible table "
            "under the hard constraints."
        )
    return reason, {"unit": unit.label, "codes": codes, "sample_messages": messages[:5]}


def _local_search(
    ctx: PlanContext, config: OptimizerConfig
) -> tuple[PlanContext, float]:
    """Improve soft score using hard-valid single moves and swaps."""

    if not config.enable_local_search or config.local_search_time_budget_seconds <= 0:
        return ctx, score_soft_preferences(ctx).score

    started = monotonic()
    best_ctx = ctx
    best_score = score_soft_preferences(ctx).score
    iterations = 0
    guests = tuple(sorted(ctx.confirmed_guests(), key=lambda guest: guest.guest_id))
    tables = tuple(sorted(ctx.tables, key=lambda table: table.table_id))

    while monotonic() - started < config.local_search_time_budget_seconds:
        if iterations >= config.max_iterations:
            break
        improved = False

        for guest in guests:
            if iterations >= config.max_iterations or monotonic() - started >= config.local_search_time_budget_seconds:
                break
            current_table = best_ctx.assignments.get(guest.guest_id)
            ordered_tables = (
                sorted(tables, key=lambda table: (-table.warmth_score, table.table_id))
                if guest.guest_type is GuestType.ELDERLY
                else tables
            )
            for table in ordered_tables:
                if iterations >= config.max_iterations or monotonic() - started >= config.local_search_time_budget_seconds:
                    break
                if table.table_id == current_table:
                    continue
                iterations += 1
                result = validate_move(
                    best_ctx,
                    ProposedMove(guest_ids=(guest.guest_id,), to_table_id=table.table_id),
                )
                if not result.ok:
                    continue
                candidate_score = score_soft_preferences(result.proposed_context).score
                if candidate_score > best_score + config.min_score_improvement:
                    best_ctx = result.proposed_context
                    best_score = candidate_score
                    improved = True
                    break

        if improved:
            continue

        for first_index, first_guest in enumerate(guests):
            if iterations >= config.max_iterations or monotonic() - started >= config.local_search_time_budget_seconds:
                break
            first_table = best_ctx.assignments.get(first_guest.guest_id)
            for second_guest in guests[first_index + 1 :]:
                if iterations >= config.max_iterations or monotonic() - started >= config.local_search_time_budget_seconds:
                    break
                second_table = best_ctx.assignments.get(second_guest.guest_id)
                if not first_table or not second_table or first_table == second_table:
                    continue
                iterations += 1
                trial_assignments = dict(best_ctx.assignments)
                trial_assignments[first_guest.guest_id] = second_table
                trial_assignments[second_guest.guest_id] = first_table
                trial_ctx = best_ctx.with_assignments(trial_assignments)
                if hard_violations(trial_ctx):
                    continue
                candidate_score = score_soft_preferences(trial_ctx).score
                if candidate_score > best_score + config.min_score_improvement:
                    best_ctx = trial_ctx
                    best_score = candidate_score
                    improved = True
                    break

        if not improved:
            break

    return best_ctx, best_score


def _preference_points(
    guest: Guest,
    table: Table,
    assignments: Mapping[str, str],
    guest_map: Mapping[str, Guest],
) -> int:
    """Translate normalized soft preferences into CP-SAT objective points."""
    points = 0
    tokens = parse_preference_tokens(guest.seating_preference)
    if guest.guest_type is GuestType.ELDERLY:
        points += table.warmth_score * 3
        if not table.near_door:
            points += 5
    else:
        points += max(0, table.warmth_score - 4)
        if table.near_door:
            points -= 3
    if "warm_table" in tokens:
        points += table.warmth_score * 2
    if "away_from_door" in tokens and not table.near_door:
        points += 8
    if "accessible" in tokens and table.accessible:
        points += 8
    for token in tokens:
        if token.startswith("table:") and token == f"table:{table.table_id.lower()}":
            points += 30
    for other_id, other_table in assignments.items():
        if other_table != table.table_id or other_id == guest.guest_id:
            continue
        other = guest_map.get(other_id)
        if other is None:
            continue
        if other.family_id == guest.family_id:
            points += 2
        if guest.friend_group and other.friend_group == guest.friend_group:
            points += 2
    return points


def _solve_with_cpsat(
    guests: Sequence[Guest],
    tables: Sequence[Table],
    *,
    config: OptimizerConfig,
    previous_assignments: Mapping[str, str] | None = None,
    hints: Mapping[str, str] | None = None,
) -> tuple[dict[str, str] | None, Mapping[str, object], str | None]:
    try:
        from ortools.sat.python import cp_model
    except Exception as exc:  # pragma: no cover - environment dependent
        return None, {"solver": "cp-sat", "solverAvailable": False, "solverError": str(exc)}, "OR-Tools CP-SAT is unavailable"

    confirmed = [g for g in guests if g.requires_seat]
    guest_ids = [g.guest_id for g in confirmed]
    table_ids = [t.table_id for t in tables]
    guest_map = {g.guest_id: g for g in confirmed}
    table_map = {t.table_id: t for t in tables}
    previous_assignments = dict(previous_assignments or {})

    model = cp_model.CpModel()
    x: dict[tuple[str, str], object] = {}
    for gid in guest_ids:
        guest = guest_map[gid]
        for tid in table_ids:
            table = table_map[tid]
            if guest.accessibility_required and not table.feasible_for_accessible_guests:
                continue
            x[(gid, tid)] = model.NewBoolVar(f"x_{gid}_{tid}")

    if hints:
        for gid in guest_ids:
            old_tid = hints.get(gid)
            for tid in table_ids:
                var = x.get((gid, tid))
                if var is not None:
                    model.AddHint(var, 1 if tid == old_tid else 0)

    for gid in guest_ids:
        vars_for_guest = [x[(gid, tid)] for tid in table_ids if (gid, tid) in x]
        if not vars_for_guest:
            return None, {"solver": "cp-sat", "solverAvailable": True, "solverStatus": "INFEASIBLE", "reason": "no_eligible_table"}, (
                f"No valid seating arrangement exists: guest {guest_map[gid].name} ({gid}) has no eligible table."
            )
        model.Add(sum(vars_for_guest) == 1)

    for tid in table_ids:
        model.Add(sum(x[(gid, tid)] for gid in guest_ids if (gid, tid) in x) <= table_map[tid].capacity)

    for guest in confirmed:
        if guest.is_child_with_guardian and guest.guardian_id in guest_map:
            for tid in table_ids:
                child_var = x.get((guest.guest_id, tid))
                guardian_var = x.get((guest.guardian_id, tid))
                if child_var is None and guardian_var is None:
                    continue
                if child_var is None or guardian_var is None:
                    if child_var is not None:
                        model.Add(child_var == 0)
                    if guardian_var is not None:
                        model.Add(guardian_var == 0)
                    continue
                model.Add(child_var == guardian_var)

    keep_apart: dict[str, list[str]] = defaultdict(list)
    for guest in confirmed:
        if guest.keep_apart_group:
            keep_apart[guest.keep_apart_group].append(guest.guest_id)
    for members in keep_apart.values():
        if len(members) < 2:
            continue
        for tid in table_ids:
            vars_in_table = [x[(gid, tid)] for gid in members if (gid, tid) in x]
            if len(vars_in_table) > 1:
                model.Add(sum(vars_in_table) <= 1)

    objective_terms = []
    for (gid, tid), var in x.items():
        points = _preference_points(guest_map[gid], table_map[tid], previous_assignments, guest_map)
        if points:
            objective_terms.append(points * var)

    def add_cohesion_bonus(members: list[str], bonus: int, prefix: str) -> None:
        """Reward the largest co-located subgroup without quadratic pair vars."""

        if len(members) < 2:
            return
        counts = []
        for tid in table_ids:
            present = [x[(gid, tid)] for gid in members if (gid, tid) in x]
            if present:
                counts.append(sum(present))
        if not counts:
            return
        largest = model.NewIntVar(1, len(members), f"{prefix}_largest")
        model.AddMaxEquality(largest, counts)
        objective_terms.append(bonus * largest)

    families: dict[str, list[str]] = defaultdict(list)
    friends: dict[str, list[str]] = defaultdict(list)
    for guest in confirmed:
        families[guest.family_id].append(guest.guest_id)
        if guest.friend_group:
            friends[guest.friend_group].append(guest.guest_id)
    for key, members in families.items():
        add_cohesion_bonus(members, 4, f"fam_{key}")
    for key, members in friends.items():
        add_cohesion_bonus(members, 2, f"fr_{key}")

    if previous_assignments and config.stability_weight > 0:
        stay_bonus = int(config.stability_weight)
        for gid, old_tid in previous_assignments.items():
            var = x.get((gid, old_tid))
            if var is not None:
                objective_terms.append(stay_bonus * var)

    # A feasibility-first model is used so CP-SAT always commits a hard-valid
    # assignment within the time budget. Soft preferences are then improved by
    # the shared local-search objective below.
    if objective_terms and config.use_soft_objective:
        model.Maximize(sum(objective_terms))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max(0.1, float(config.solver_time_limit_seconds))
    solver.parameters.num_search_workers = max(1, int(config.solver_workers))
    if hints:
        # Use the deterministic feasible hint as the search anchor. CP-SAT still
        # verifies every hard constraint before returning the assignment.
        solver.parameters.fix_variables_to_their_hinted_value = True
    status = solver.Solve(model)
    status_name = solver.StatusName(status)
    details: dict[str, object] = {
        "solver": "cp-sat",
        "solverAvailable": True,
        "solverStatus": status_name,
        "objectiveValue": solver.ObjectiveValue() if status in (cp_model.OPTIMAL, cp_model.FEASIBLE) else None,
        "wallTimeSeconds": round(solver.WallTime(), 4),
    }
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        if status == cp_model.INFEASIBLE:
            reason = "No valid seating arrangement exists for the confirmed guests under the hard constraints."
        elif status == cp_model.MODEL_INVALID:
            reason = "The seating constraint model is invalid."
        else:
            reason = f"CP-SAT could not find a feasible seating arrangement ({status_name})."
        return None, details, reason

    assignments = {
        gid: tid
        for gid in guest_ids
        for tid in table_ids
        if (gid, tid) in x and solver.BooleanValue(x[(gid, tid)])
    }
    return assignments, details, None


def _quick_assignments(
    guests: Sequence[Guest],
    tables: Sequence[Table],
    *,
    previous_assignments: Mapping[str, str] | None = None,
) -> dict[str, str] | None:
    """Fast deterministic hard-valid assignment used as a CP-SAT hint/fallback."""

    units = build_assignment_units(guests, tables)
    ordered = tuple(sorted(units, key=lambda unit: (unit.priority, -unit.size, unit.unit_id)))
    assignments: dict[str, str] = {}
    placed_guests: tuple[Guest, ...] = ()
    pending = list(ordered)
    while pending:
        unit = pending.pop(0)
        for table in _candidate_tables(unit, tables, assignments):
            if unit.requires_accessible and not table.feasible_for_accessible_guests:
                continue
            if _remaining_capacity(table, assignments) < unit.size:
                continue
            trial = dict(assignments)
            for guest in unit.guests:
                trial[guest.guest_id] = table.table_id
            trial_ctx = build_context(placed_guests + unit.guests, tables, trial)
            if any(not result.ok for result in validate_partial(trial_ctx)):
                continue
            assignments = trial
            placed_guests += unit.guests
            break
        else:
            if unit.size > 1 and unit.kind != "guardian_bundle":
                midpoint = unit.size // 2
                pending = [
                    replace(unit, unit_id=f"{unit.unit_id}A", guests=unit.guests[:midpoint]),
                    replace(unit, unit_id=f"{unit.unit_id}B", guests=unit.guests[midpoint:]),
                    *pending,
                ]
                continue
            return None
    return assignments


def optimize(
    guests: Iterable[Guest],
    tables: Iterable[Table],
    *,
    plan_id: str = "plan",
    config: OptimizerConfig | None = None,
    previous_assignments: Mapping[str, str] | None = None,
) -> OptimizationResult:
    """Generate a validated seating plan or an explicit infeasibility result."""

    config = config or OptimizerConfig()
    guest_tuple = tuple(guests)
    table_tuple = tuple(tables)

    reason, details = _global_feasibility(guest_tuple, table_tuple)
    if reason:
        return OptimizationResult(
            success=False,
            infeasibility_reason=reason,
            infeasibility_details=details,
            stats=details,
        )

    solver_details: Mapping[str, object] = {}
    chosen_ctx: PlanContext | None = None
    units_out: tuple[AssignmentUnit, ...] = build_assignment_units(guest_tuple, table_tuple)
    solver_name = "greedy"
    cp_reason: str | None = None
    quick = _quick_assignments(
        guest_tuple, table_tuple, previous_assignments=previous_assignments
    )

    if config.use_cpsat:
        assignments, solver_details, cp_reason = _solve_with_cpsat(
            guest_tuple,
            table_tuple,
            config=config,
            previous_assignments=previous_assignments,
            hints=quick,
        )
        if assignments is not None:
            chosen_ctx = build_context(guest_tuple, table_tuple, assignments)
            solver_name = "cp-sat"
        elif solver_details.get("solverStatus") == "INFEASIBLE":
            return OptimizationResult(
                success=False,
                infeasibility_reason=cp_reason,
                infeasibility_details=solver_details,
                stats={**details, **dict(solver_details)},
            )

    if chosen_ctx is None:
        if quick is None:
            return OptimizationResult(
                success=False,
                infeasibility_reason="No valid seating arrangement exists under the hard constraints.",
                infeasibility_details=dict(solver_details),
                units=units_out,
                stats={**details, **dict(solver_details)},
            )
        chosen_ctx = build_context(guest_tuple, table_tuple, quick)
        solver_name = "greedy"

    validation_before_search = validate_plan(chosen_ctx)
    if not validation_before_search.valid:
        return OptimizationResult(
            success=False,
            validation=validation_before_search,
            soft_score=validation_before_search.soft,
            violations=validation_before_search.violations,
            infeasibility_reason=(
                "Solver output failed independent hard constraint validation: "
                + "; ".join(violation.message for violation in validation_before_search.violations)
            ),
            units=units_out,
            stats={**details, **dict(solver_details), "solver": solver_name},
        )

    improved_ctx, improved_score = _local_search(chosen_ctx, config)
    validation = validate_plan(improved_ctx)
    if not validation.valid:
        return OptimizationResult(
            success=False,
            validation=validation,
            soft_score=validation.soft,
            violations=validation.violations,
            infeasibility_reason="Solver output failed independent hard constraint validation.",
            units=units_out,
            stats={**details, **dict(solver_details), "solver": solver_name},
        )

    explanations = build_explanations(improved_ctx)
    moved_guests = 0
    if previous_assignments:
        for guest_id, table_id in improved_ctx.assignments.items():
            if previous_assignments.get(guest_id) and previous_assignments.get(guest_id) != table_id:
                moved_guests += 1

    plan = Plan(
        plan_id=plan_id,
        guests=guest_tuple,
        tables=table_tuple,
        assignments=dict(improved_ctx.assignments),
        explanations=explanations,
        version=1,
    )

    stats: dict[str, object] = {
        **details,
        **dict(solver_details),
        "solver": solver_name,
        "assigned_guests": len(improved_ctx.assignments),
        "tables_used": len(
            {table_id for table_id in improved_ctx.assignments.values() if table_id}
        ),
        "units": len(units_out),
        "score_before_local_search": validation_before_search.soft.score,
        "score_after_local_search": improved_score,
        "stability_moved_guests": moved_guests,
    }

    return OptimizationResult(
        success=True,
        plan=plan,
        validation=validation,
        soft_score=validation.soft,
        explanations=explanations,
        violations=validation.violations,
        units=units_out,
        stats=stats,
    )
