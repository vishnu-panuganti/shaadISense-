"""Shared API metrics so every endpoint reports the same numbers."""

from __future__ import annotations

from typing import Any

from domain.models import Plan, RSVP, ValidationReport


def plan_metrics(
    plan: Plan,
    validation: ValidationReport,
    *,
    guests_moved: int = 0,
    tables_affected: int = 0,
) -> dict[str, Any]:
    return {
        "confirmedGuests": sum(guest.rsvp is RSVP.CONFIRMED for guest in plan.guests),
        "assignedGuests": len(plan.assignments),
        "tablesUsed": len(
            {table_id for table_id in plan.assignments.values() if table_id}
        ),
        "hardViolations": validation.hard_violation_count,
        "softScore": validation.soft.score,
        "guestsMoved": guests_moved,
        "tablesAffected": tables_affected,
        "unmetPreferences": list(validation.soft.unmet_preferences),
    }
