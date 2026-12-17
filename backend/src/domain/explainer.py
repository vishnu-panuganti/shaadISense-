"""Human-readable, rule-derived placement explanations.

No LLM is used. Every statement is derived from the same constraint and
preference helpers used by the optimiser and validator.
"""

from __future__ import annotations

from collections import Counter, defaultdict

from .constraints import is_preference_satisfied, parse_preference_tokens
from .models import Guest, GuestType, PlanContext


def _family_counts(ctx: PlanContext) -> dict[str, Counter[str]]:
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    for guest in ctx.confirmed_guests():
        table_id = ctx.assignments.get(guest.guest_id)
        if table_id:
            counts[guest.family_id][table_id] += 1
    return counts


def _friend_counts(ctx: PlanContext) -> dict[str, Counter[str]]:
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    for guest in ctx.confirmed_guests():
        table_id = ctx.assignments.get(guest.guest_id)
        if guest.friend_group and table_id:
            counts[guest.friend_group][table_id] += 1
    return counts


def _keep_apart_partners(ctx: PlanContext, guest: Guest) -> tuple[Guest, ...]:
    if not guest.keep_apart_group:
        return ()
    guest_table = ctx.assignments.get(guest.guest_id)
    return tuple(
        other
        for other in ctx.confirmed_guests()
        if other.guest_id != guest.guest_id
        and other.keep_apart_group == guest.keep_apart_group
        and ctx.assignments.get(other.guest_id) == guest_table
    )


def explain_placement(ctx: PlanContext, guest: Guest) -> str:
    table_map = {table.table_id: table for table in ctx.tables}
    table = table_map.get(ctx.assignments.get(guest.guest_id, ""))
    if table is None:
        return f"{guest.name} ({guest.guest_id}) has no table assignment."

    reasons: list[str] = [f"assigned to {table.table_id}"]

    if table.warmth_score >= 8:
        reasons.append(f"it has a high warmth score ({table.warmth_score})")
    elif table.warmth_score <= 4:
        reasons.append(f"it is a lower-warmth table ({table.warmth_score})")
    else:
        reasons.append(f"it has a moderate warmth score ({table.warmth_score})")

    reasons.append("it is away from cold draughts" if not table.near_door else "it is near a door")

    if guest.accessibility_required:
        reasons.append("it is an accessible table")
    if guest.guest_type is GuestType.ELDERLY:
        reasons.append("elderly warmth priority was applied")

    if guest.is_child_with_guardian:
        guardian = next((g for g in ctx.guests if g.guest_id == guest.guardian_id), None)
        if guardian is not None:
            reasons.append(
                f"it matches guardian {guardian.name} ({guardian.guest_id})"
            )

    if guest.keep_apart_group:
        partners = _keep_apart_partners(ctx, guest)
        if partners:
            names = " and ".join(partner.name for partner in partners)
            reasons.append(f"keep-apart conflict remains with {names}")
        else:
            reasons.append(f"it keeps keep-apart group {guest.keep_apart_group} separate")

    family_count = _family_counts(ctx).get(guest.family_id, Counter()).get(table.table_id, 0)
    if family_count > 1:
        reasons.append(f"{family_count - 1} family member(s) share the table")

    if guest.friend_group:
        friend_count = _friend_counts(ctx).get(guest.friend_group, Counter()).get(table.table_id, 0)
        if friend_count > 1:
            reasons.append(f"{friend_count - 1} friend(s) share the table")

    unmet = [
        token
        for token in parse_preference_tokens(guest.seating_preference)
        if not is_preference_satisfied(ctx, guest, token, table)
    ]
    if unmet:
        reasons.append(f"unmet preference(s): {', '.join(unmet)}")

    return f"{guest.name} ({guest.guest_id}) was {', '.join(reasons)}."


def build_explanations(ctx: PlanContext) -> dict[str, str]:
    return {
        guest.guest_id: explain_placement(ctx, guest)
        for guest in ctx.confirmed_guests()
    }
