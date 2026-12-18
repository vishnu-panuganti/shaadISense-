"""Handlers for reading a plan, editing it manually and repairing RSVP changes."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Mapping, Sequence

from adapters.schemas import (
    guests_from_dicts,
    move_validation_to_dict,
    plan_to_dict,
    reoptimization_to_dict,
    validation_to_dict,
)
from adapters.storage import PlanStore
from domain.constraints import validate_move
from domain.explainer import build_explanations
from domain.models import Plan, ProposedMove
from domain.optimizer import OptimizerConfig
from domain.reoptimizer import reoptimize
from domain.validator import validate_plan
from handlers.metrics import plan_metrics


def get_plan_handler(store: PlanStore, plan_id: str) -> dict[str, Any]:
    plan = store.get_plan(plan_id)
    report = validate_plan(plan.to_context())
    return {
        "success": report.valid,
        "plan": plan_to_dict(plan),
        "validation": validation_to_dict(report),
        "metrics": plan_metrics(plan, report),
    }


def validate_move_handler(
    store: PlanStore,
    plan_id: str,
    *,
    guest_ids: Sequence[str],
    to_table_id: str,
    from_table_id: str | None = None,
    swap_with_guest_ids: Sequence[str] = (),
) -> dict[str, Any]:
    plan = store.get_plan(plan_id)
    move = ProposedMove(
        guest_ids=tuple(guest_ids),
        to_table_id=to_table_id,
        from_table_id=from_table_id,
        swap_with_guest_ids=tuple(swap_with_guest_ids),
    )
    result = validate_move(plan.to_context(), move)
    payload = move_validation_to_dict(result)
    payload["planId"] = plan_id
    return payload


def commit_move_handler(
    store: PlanStore,
    plan_id: str,
    *,
    guest_ids: Sequence[str],
    to_table_id: str,
    from_table_id: str | None = None,
    swap_with_guest_ids: Sequence[str] = (),
) -> dict[str, Any]:
    plan = store.get_plan(plan_id)
    move = ProposedMove(
        guest_ids=tuple(guest_ids),
        to_table_id=to_table_id,
        from_table_id=from_table_id,
        swap_with_guest_ids=tuple(swap_with_guest_ids),
    )
    validation_result = validate_move(plan.to_context(), move)
    if not validation_result.ok:
        payload = move_validation_to_dict(validation_result)
        payload.update({"success": False, "planId": plan_id})
        return payload

    proposed_ctx = validation_result.proposed_context
    report = validate_plan(proposed_ctx)
    if not report.valid:
        return {
            "success": False,
            "planId": plan_id,
            "message": "Move would produce an invalid plan.",
            "violations": [
                {"code": item.code, "message": item.message}
                for item in report.violations
            ],
        }

    committed = replace(
        plan,
        assignments=dict(proposed_ctx.assignments),
        explanations=build_explanations(proposed_ctx),
        version=plan.version + 1,
        previous_plan_id=plan.plan_id,
    )
    store.save_plan(committed)
    return {
        "success": True,
        "planId": plan_id,
        "message": validation_result.message,
        "plan": plan_to_dict(committed),
        "validation": validation_to_dict(report),
        "metrics": plan_metrics(committed, report),
    }


def restore_plan_handler(
    store: PlanStore, plan_id: str, snapshot: Mapping[str, Any]
) -> dict[str, Any]:
    """Validate and persist an undo/redo snapshot sent by the frontend."""

    current = store.get_plan(plan_id)
    # Accept either a raw plan payload or a HistorySnapshot {plan, validation, metrics}.
    plan_snapshot = snapshot.get("plan") if isinstance(snapshot.get("plan"), Mapping) else snapshot
    if not isinstance(plan_snapshot, Mapping):
        return {
            "success": False,
            "planId": plan_id,
            "message": "Invalid history snapshot.",
        }

    guest_payloads = plan_snapshot.get("guests")
    guests = (
        guests_from_dicts(guest_payloads)
        if guest_payloads is not None
        else tuple(current.guests)
    )
    assignments = {
        str(guest_id): str(table_id)
        for guest_id, table_id in plan_snapshot.get("assignments", {}).items()
        if table_id
    }
    candidate = Plan(
        plan_id=plan_id,
        guests=guests,
        tables=current.tables,
        assignments=assignments,
        version=current.version + 1,
        previous_plan_id=current.plan_id,
    )
    report = validate_plan(candidate.to_context())
    if not report.valid:
        return {
            "success": False,
            "planId": plan_id,
            "message": "That history snapshot is no longer valid.",
            "violations": validation_to_dict(report)["violations"],
        }

    candidate.explanations = build_explanations(candidate.to_context())
    store.save_guests(plan_id, candidate.guests)
    store.save_plan(candidate)
    return {
        "success": True,
        "planId": plan_id,
        "plan": plan_to_dict(candidate),
        "validation": validation_to_dict(report),
        "metrics": plan_metrics(candidate, report),
    }


def reoptimize_handler(
    store: PlanStore,
    plan_id: str,
    *,
    venue_id: str | None = None,
    updated_guests: Sequence[Mapping[str, Any]] | None = None,
    config: OptimizerConfig | None = None,
) -> dict[str, Any]:
    current = store.get_plan(plan_id)
    tables = store.get_venue(venue_id) if venue_id else current.tables
    guests = (
        guests_from_dicts(updated_guests)
        if updated_guests is not None
        else store.get_guests(plan_id)
    )

    result = reoptimize(current, guests, tables, config=config)
    payload = reoptimization_to_dict(result)
    payload["planId"] = plan_id
    if result.success and result.plan is not None and result.validation is not None:
        store.save_guests(plan_id, result.plan.guests)
        store.save_plan(result.plan)
        payload["metrics"] = plan_metrics(
            result.plan,
            result.validation,
            guests_moved=len(result.guests_moved),
            tables_affected=len(result.tables_affected),
        )
    return payload
