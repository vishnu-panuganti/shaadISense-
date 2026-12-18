"""Local generate-plan handler scaffold.

Day 4 will wrap this pure function in a Lambda handler behind API Gateway.
"""

from __future__ import annotations

from typing import Any

from adapters.schemas import plan_to_dict, validation_to_dict
from adapters.storage import PlanStore
from domain.optimizer import OptimizationResult, OptimizerConfig, optimize
from handlers.metrics import plan_metrics


def generate_plan(
    store: PlanStore,
    *,
    plan_id: str,
    venue_id: str = "winter_banquet_hall_v1",
    config: OptimizerConfig | None = None,
) -> dict[str, Any]:
    """Load guests/tables, optimise, validate, persist and return the plan."""

    guests = store.get_guests(plan_id)
    tables = store.get_venue(venue_id)
    result = optimize(guests, tables, plan_id=plan_id, config=config)

    payload: dict[str, Any] = {
        "success": result.success,
        "planId": plan_id,
        "venueId": venue_id,
        "stats": dict(result.stats),
    }

    if not result.success or result.plan is None or result.validation is None:
        payload["infeasibilityReason"] = result.infeasibility_reason
        payload["infeasibilityDetails"] = dict(result.infeasibility_details)
        payload["violations"] = [
            {"code": violation.code, "message": violation.message}
            for violation in result.violations
        ]
        return payload

    store.save_plan(result.plan)
    payload.update(
        {
            "plan": plan_to_dict(result.plan),
            "validation": validation_to_dict(result.validation),
            "metrics": plan_metrics(result.plan, result.validation),
            "explanations": dict(result.explanations),
        }
    )
    return payload
