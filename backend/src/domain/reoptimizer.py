"""Stability-aware RSVP re-optimisation.

When RSVPs change, unaffected guests keep their seats. Only added, changed or
displaced guests are moved, and every repair step is checked with the shared
hard constraint rules. A full re-optimisation is used only as a last resort.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace
from typing import Iterable, Mapping, Sequence

from .constraints import score_soft_preferences, validate_move, validate_partial
from .explainer import build_explanations
from .models import (
    Guest,
    Plan,
    PlanContext,
    ProposedMove,
    Table,
    ValidationReport,
    build_context,
)
from .optimizer import (
    AssignmentUnit,
    OptimizationResult,
    OptimizerConfig,
    build_assignment_units,
    candidate_tables,
    check_global_feasibility,
    optimize,
    remaining_capacity,
)
from .validator import validate_plan


@dataclass(frozen=True)
class ReoptimizationResult:
    success: bool
    plan: Plan | None = None
    validation: ValidationReport | None = None
    before_soft_score: float = 0.0
    after_soft_score: float = 0.0
    guests_added: tuple[str, ...] = ()
    guests_removed: tuple[str, ...] = ()
    guests_changed: tuple[str, ...] = ()
    guests_moved: tuple[str, ...] = ()
    moved_guest_ids: tuple[str, ...] = ()
    tables_affected: tuple[str, ...] = ()
    infeasibility_reason: str | None = None
    stats: Mapping[str, object] = field(default_factory=dict)


def _guest_signature(guest: Guest) -> tuple[object, ...]:
    data = asdict(guest)
    return tuple(
        data[key].value if hasattr(data[key], "value") else data[key]
        for key in (
            "name",
            "family_id",
            "rsvp",
            "guest_type",
            "guardian_id",
            "accessibility_required",
            "friend_group",
            "keep_apart_group",
            "seating_preference",
        )
    )


def _classify_changes(
    old_plan: Plan, updated_guests: Sequence[Guest]
) -> tuple[set[str], set[str], set[str]]:
    old_map = {guest.guest_id: guest for guest in old_plan.guests}
    new_map = {guest.guest_id: guest for guest in updated_guests}

    changed: set[str] = set()
    for guest_id in old_map.keys() & new_map.keys():
        if _guest_signature(old_map[guest_id]) != _guest_signature(new_map[guest_id]):
            changed.add(guest_id)
    changed.update(new_map.keys() - old_map.keys())

    # A child whose guardian was added/changed/declined cannot keep an old seat.
    while True:
        expanded = set(changed)
        for guest in updated_guests:
            if guest.is_child_with_guardian and guest.guardian_id in changed:
                expanded.add(guest.guest_id)
        if expanded == changed:
            break
        changed = expanded

    old_confirmed = {guest.guest_id for guest in old_plan.guests if guest.requires_seat}
    new_confirmed = {guest.guest_id for guest in updated_guests if guest.requires_seat}
    removed = (old_confirmed - new_confirmed) | (changed & old_confirmed)
    added = (new_confirmed - old_confirmed) | (changed & new_confirmed)
    return added, removed, changed


def _destination_tables(
    guest: Guest, tables: Sequence[Table], assignments: Mapping[str, str]
) -> list[Table]:
    eligible = [
        table
        for table in tables
        if (not guest.accessibility_required or table.accessible)
        and remaining_capacity(table, assignments) > 0
    ]
    return sorted(
        eligible,
        key=lambda table: (
            -remaining_capacity(table, assignments),
            -table.warmth_score,
            table.table_id,
        ),
    )


def _free_seats_for_unit(
    table: Table,
    unit: AssignmentUnit,
    base_guests: Sequence[Guest],
    assignments: Mapping[str, str],
    tables: Sequence[Table],
) -> tuple[dict[str, str], set[str]] | None:
    needed = unit.size - remaining_capacity(table, assignments)
    if needed <= 0:
        return dict(assignments), set()

    trial = dict(assignments)
    moved: set[str] = set()
    protected = {
        guest.guardian_id
        for guest in unit.guests
        if guest.is_child_with_guardian and guest.guardian_id
    }
    guest_map = {guest.guest_id: guest for guest in base_guests}
    occupants = sorted(
        guest_id for guest_id, table_id in trial.items() if table_id == table.table_id
    )

    for guest_id in occupants:
        if needed <= 0:
            break
        if guest_id in protected:
            continue
        guest = guest_map.get(guest_id)
        if guest is None:
            continue
        for destination in _destination_tables(guest, tables, trial):
            if destination.table_id == table.table_id:
                continue
            candidate = dict(trial)
            candidate[guest_id] = destination.table_id
            partial_ctx = build_context(base_guests, tables, candidate)
            if any(not result.ok for result in validate_partial(partial_ctx)):
                continue
            trial = candidate
            moved.add(guest_id)
            needed -= 1
            break

    if needed > 0:
        return None
    return trial, moved


def _find_placement(
    unit: AssignmentUnit,
    base_guests: Sequence[Guest],
    tables: Sequence[Table],
    assignments: Mapping[str, str],
    added_ids: set[str],
) -> tuple[dict[str, str], set[str], float] | None:
    forced_tables: set[str] = set()
    for guest in unit.guests:
        if guest.is_child_with_guardian and guest.guardian_id not in added_ids:
            guardian_table = assignments.get(guest.guardian_id or "")
            if guardian_table:
                forced_tables.add(guardian_table)

    if forced_tables:
        options = [table for table in tables if table.table_id in forced_tables]
        options.sort(key=lambda table: table.table_id)
    else:
        options = candidate_tables(unit, tables, assignments)

    best: tuple[float, dict[str, str], set[str]] | None = None
    for table in options:
        if not table.accessible and unit.requires_accessible:
            continue
        if forced_tables and remaining_capacity(table, assignments) < unit.size:
            continue

        freed = _free_seats_for_unit(table, unit, base_guests, assignments, tables)
        if freed is None:
            continue
        trial_assignments, displaced = freed

        for guest in unit.guests:
            trial_assignments[guest.guest_id] = table.table_id
        trial_ctx = build_context([*base_guests, *unit.guests], tables, trial_assignments)
        if any(not result.ok for result in validate_partial(trial_ctx)):
            continue

        score = score_soft_preferences(trial_ctx).score
        # Prefer stability: a valid zero-displacement move beats a slightly
        # softer plan that disturbs confirmed guests.
        rank = score - (2.0 * len(displaced))
        if best is None or rank > best[0]:
            best = (rank, trial_assignments, displaced)

    if best is None:
        return None
    return best[1], best[2], best[0]


def _place_added_units(
    units: Sequence[AssignmentUnit],
    base_guests: Sequence[Guest],
    tables: Sequence[Table],
    assignments: Mapping[str, str],
    added_ids: set[str],
) -> tuple[dict[str, str], set[str], str | None]:
    final_assignments = dict(assignments)
    displaced_ids: set[str] = set()
    pending = list(units)

    while pending:
        unit = pending.pop(0)
        choice = _find_placement(unit, base_guests, tables, final_assignments, added_ids)
        if choice is None:
            if unit.size > 1 and unit.kind != "guardian_bundle":
                midpoint = unit.size // 2
                left = replace(
                    unit,
                    unit_id=f"{unit.unit_id}A",
                    guests=unit.guests[:midpoint],
                )
                right = replace(
                    unit,
                    unit_id=f"{unit.unit_id}B",
                    guests=unit.guests[midpoint:],
                )
                pending = [left, right, *pending]
                continue
            return (
                final_assignments,
                displaced_ids,
                f"Added guest group {unit.label} has no compatible table without "
                "moving unrelated confirmed guests.",
            )
        final_assignments, displaced, _ = choice
        displaced_ids.update(displaced)

    return final_assignments, displaced_ids, None


def _repair_hard_violations(ctx: PlanContext, tables: Sequence[Table]) -> PlanContext | None:
    current = ctx
    for _ in range(80):
        report = validate_plan(current)
        if report.valid:
            return current
        if report.violations[0].code == "unique_assignment":
            return None

        candidates: list[str] = []
        for violation in report.violations:
            for guest_id in violation.affected:
                if guest_id not in candidates:
                    candidates.append(guest_id)
        if not candidates:
            return None

        best: tuple[int, float, PlanContext] | None = None
        for guest_id in candidates:
            for table in sorted(tables, key=lambda candidate: candidate.table_id):
                if table.table_id == current.assignments.get(guest_id):
                    continue
                result = validate_move(
                    current, ProposedMove(guest_ids=(guest_id,), to_table_id=table.table_id)
                )
                if not result.ok:
                    continue
                proposed_report = validate_plan(result.proposed_context)
                if proposed_report.hard_violation_count >= report.hard_violation_count:
                    continue
                rank = (proposed_report.hard_violation_count, -proposed_report.soft.score)
                if best is None or rank < best[:2]:
                    best = (rank[0], rank[1], result.proposed_context)
        if best is None:
            return None
        current = best[2]

    return current if validate_plan(current).valid else None


def _improve_changed_guests(
    ctx: PlanContext,
    tables: Sequence[Table],
    movable_ids: set[str],
    max_passes: int = 3,
) -> PlanContext:
    current = ctx
    best_score = score_soft_preferences(current).score

    for _ in range(max_passes):
        improved = False
        for guest_id in sorted(movable_ids):
            guest = current.guest_by_id(guest_id)
            if guest is None or not guest.requires_seat:
                continue
            current_table = current.assignments.get(guest_id)
            for table in sorted(tables, key=lambda candidate: candidate.table_id):
                if table.table_id == current_table:
                    continue
                result = validate_move(
                    current, ProposedMove(guest_ids=(guest_id,), to_table_id=table.table_id)
                )
                if not result.ok:
                    continue
                score = score_soft_preferences(result.proposed_context).score
                if score > best_score + 0.01:
                    current = result.proposed_context
                    best_score = score
                    improved = True
                    break
        if not improved:
            break

    return current


def _fallback_plan(
    old_plan: Plan,
    updated_guests: Sequence[Guest],
    tables: Sequence[Table],
    config: OptimizerConfig,
    *,
    previous_assignments: Mapping[str, str] | None = None,
) -> tuple[OptimizationResult, Plan] | None:
    result = optimize(
        updated_guests,
        tables,
        plan_id=old_plan.plan_id,
        config=config,
        previous_assignments=previous_assignments,
    )
    if not result.success or result.plan is None:
        return None
    plan = replace(
        result.plan,
        version=old_plan.version + 1,
        previous_plan_id=old_plan.plan_id,
    )
    return result, plan


def reoptimize(
    old_plan: Plan,
    updated_guests: Iterable[Guest],
    tables: Sequence[Table] | None = None,
    *,
    config: OptimizerConfig | None = None,
) -> ReoptimizationResult:
    """Repair an existing plan after RSVP/guest changes with minimal movement."""

    config = config or OptimizerConfig(local_search_time_budget_seconds=0.5)
    config = replace(
        config,
        stability_weight=max(config.stability_weight, 100.0),
        local_search_time_budget_seconds=min(config.local_search_time_budget_seconds, 0.5),
    )
    table_tuple = tuple(tables if tables is not None else old_plan.tables)
    updated_tuple = tuple(updated_guests)
    before_report = validate_plan(old_plan.to_context())

    reason, details = check_global_feasibility(updated_tuple, table_tuple)
    if reason:
        return ReoptimizationResult(
            success=False,
            before_soft_score=before_report.soft.score,
            after_soft_score=before_report.soft.score,
            infeasibility_reason=reason,
            stats=dict(details),
        )

    added_ids, removed_ids, changed_ids = _classify_changes(old_plan, updated_tuple)
    assignments = {
        guest_id: table_id
        for guest_id, table_id in old_plan.assignments.items()
        if guest_id not in removed_ids
    }
    base_guests = tuple(
        guest for guest in updated_tuple if guest.guest_id not in added_ids
    )

    added_guests = tuple(
        guest for guest in updated_tuple if guest.guest_id in added_ids
    )
    units = tuple(
        sorted(
            build_assignment_units(added_guests, table_tuple),
            key=lambda unit: (unit.priority, -unit.size, unit.unit_id),
        )
    )

    assignments, displaced_ids, placement_error = _place_added_units(
        units, base_guests, table_tuple, assignments, added_ids
    )
    if placement_error:
        fallback = _fallback_plan(
            old_plan,
            updated_tuple,
            table_tuple,
            config,
            previous_assignments=old_plan.assignments,
        )
        if fallback is None:
            return ReoptimizationResult(
                success=False,
                before_soft_score=before_report.soft.score,
                after_soft_score=before_report.soft.score,
                guests_added=tuple(sorted(added_ids)),
                infeasibility_reason=placement_error,
                stats=dict(details),
            )
        _, fallback_plan = fallback
        return _build_result(
            old_plan,
            fallback_plan,
            validate_plan(fallback_plan.to_context()),
            added_ids,
            removed_ids,
            changed_ids,
            set(),
            before_report.soft.score,
            details,
            used_fallback=True,
            infeasibility_reason=None,
        )

    candidate_ctx = build_context(updated_tuple, table_tuple, assignments)
    repaired_ctx = _repair_hard_violations(candidate_ctx, table_tuple)
    if repaired_ctx is None:
        fallback = _fallback_plan(
            old_plan,
            updated_tuple,
            table_tuple,
            config,
            previous_assignments=old_plan.assignments,
        )
        if fallback is None:
            return ReoptimizationResult(
                success=False,
                before_soft_score=before_report.soft.score,
                after_soft_score=before_report.soft.score,
                guests_added=tuple(sorted(added_ids)),
                infeasibility_reason=(
                    "No valid seating arrangement exists after applying the RSVP changes."
                ),
                stats=dict(details),
            )
        _, fallback_plan = fallback
        return _build_result(
            old_plan,
            fallback_plan,
            validate_plan(fallback_plan.to_context()),
            added_ids,
            removed_ids,
            changed_ids,
            set(),
            before_report.soft.score,
            details,
            used_fallback=True,
            infeasibility_reason=None,
        )

    movable_ids = set(added_ids) | displaced_ids
    movable_ids.update(
        guest_id
        for guest_id, table_id in repaired_ctx.assignments.items()
        if guest_id in old_plan.assignments
        and old_plan.assignments[guest_id] != table_id
    )
    improved_ctx = _improve_changed_guests(
        repaired_ctx, table_tuple, movable_ids, max_passes=3
    )
    final_report = validate_plan(improved_ctx)
    if not final_report.valid:
        fallback = _fallback_plan(
            old_plan,
            updated_tuple,
            table_tuple,
            config,
            previous_assignments=old_plan.assignments,
        )
        if fallback is None:
            return ReoptimizationResult(
                success=False,
                before_soft_score=before_report.soft.score,
                after_soft_score=before_report.soft.score,
                guests_added=tuple(sorted(added_ids)),
                infeasibility_reason=(
                    "No valid seating arrangement exists after applying the RSVP changes."
                ),
                stats=dict(details),
            )
        _, fallback_plan = fallback
        return _build_result(
            old_plan,
            fallback_plan,
            validate_plan(fallback_plan.to_context()),
            added_ids,
            removed_ids,
            changed_ids,
            set(),
            before_report.soft.score,
            details,
            used_fallback=True,
            infeasibility_reason=None,
        )

    new_plan = Plan(
        plan_id=old_plan.plan_id,
        guests=updated_tuple,
        tables=table_tuple,
        assignments=dict(improved_ctx.assignments),
        explanations=build_explanations(improved_ctx),
        version=old_plan.version + 1,
        previous_plan_id=old_plan.plan_id,
    )
    return _build_result(
        old_plan,
        new_plan,
        final_report,
        added_ids,
        removed_ids,
        changed_ids,
        displaced_ids,
        before_report.soft.score,
        details,
        used_fallback=False,
        infeasibility_reason=None,
    )


def _build_result(
    old_plan: Plan,
    new_plan: Plan,
    report: ValidationReport,
    added_ids: set[str],
    removed_ids: set[str],
    changed_ids: set[str],
    displaced_ids: set[str],
    before_soft_score: float,
    details: Mapping[str, object],
    *,
    used_fallback: bool,
    infeasibility_reason: str | None,
) -> ReoptimizationResult:
    old_confirmed = {guest.guest_id for guest in old_plan.guests if guest.requires_seat}
    new_confirmed = {guest.guest_id for guest in new_plan.guests if guest.requires_seat}

    moved_existing = sorted(
        guest_id
        for guest_id in old_confirmed & new_confirmed
        if old_plan.assignments.get(guest_id) != new_plan.assignments.get(guest_id)
    )
    tables_affected: set[str] = set()
    for guest_id in added_ids | set(moved_existing):
        table_id = new_plan.assignments.get(guest_id)
        if table_id:
            tables_affected.add(table_id)
    for guest_id in removed_ids | set(moved_existing):
        table_id = old_plan.assignments.get(guest_id)
        if table_id:
            tables_affected.add(table_id)

    report = replace(
        report,
        soft=score_soft_preferences(
            new_plan.to_context(), previous_assignments=old_plan.assignments
        ),
    )
    stats: dict[str, object] = {
        **dict(details),
        "added": len(added_ids),
        "removed": len(removed_ids),
        "changed": len(changed_ids),
        "moved": len(moved_existing),
        "displaced": len(displaced_ids),
        "tables_affected": len(tables_affected),
        "before_soft_score": before_soft_score,
        "after_soft_score": report.soft.score,
        "used_fallback": used_fallback,
    }

    return ReoptimizationResult(
        success=report.valid and not infeasibility_reason,
        plan=new_plan,
        validation=report,
        before_soft_score=before_soft_score,
        after_soft_score=report.soft.score,
        guests_added=tuple(sorted(added_ids)),
        guests_removed=tuple(sorted(removed_ids)),
        guests_changed=tuple(sorted(changed_ids)),
        guests_moved=tuple(moved_existing),
        moved_guest_ids=tuple(moved_existing),
        tables_affected=tuple(sorted(tables_affected)),
        infeasibility_reason=infeasibility_reason,
        stats=stats,
    )
