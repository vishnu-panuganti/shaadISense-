"""Independent full-plan validation.

This module deliberately does not trust optimiser output. It re-runs every hard
constraint from `constraints.py` and computes the soft score from scratch.
"""

from __future__ import annotations

from .constraints import hard_violations, score_soft_preferences, validate_hard
from .models import Plan, PlanContext, ValidationReport


def validate_plan(ctx: PlanContext) -> ValidationReport:
    hard_results = validate_hard(ctx)
    violations = tuple(result for result in hard_results if not result.ok)
    return ValidationReport(
        valid=not violations,
        hard_results=hard_results,
        violations=violations,
        soft=score_soft_preferences(ctx),
        hard_violation_count=len(violations),
    )


def validate_saved_plan(plan: Plan) -> ValidationReport:
    return validate_plan(plan.to_context())
