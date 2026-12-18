"""Request/response shapes shared by Lambda handlers and the frontend client."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Iterable, Mapping

from domain.constraints import score_soft_preferences
from domain.models import Guest, Plan, ValidationReport
from domain.reoptimizer import ReoptimizationResult
from domain.normalize import NormalizationReport


@dataclass(frozen=True)
class UploadRequest:
    filename: str
    content: str


@dataclass(frozen=True)
class GeneratePlanRequest:
    plan_id: str
    venue_id: str = "winter_banquet_hall_v1"


@dataclass(frozen=True)
class ValidateMoveRequest:
    plan_id: str
    guest_ids: tuple[str, ...]
    to_table_id: str
    from_table_id: str | None = None
    swap_with_guest_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class ReoptimiseRequest:
    plan_id: str
    venue_id: str = "winter_banquet_hall_v1"


def guest_to_dict(guest: Guest) -> dict[str, Any]:
    payload = asdict(guest)
    payload["rsvp"] = guest.rsvp.value
    payload["guest_type"] = guest.guest_type.value
    return payload


def normalization_to_dict(report: NormalizationReport) -> dict[str, Any]:
    return {
        "ok": report.ok,
        "guests": [guest_to_dict(guest) for guest in report.guests],
        "issues": [asdict(issue) for issue in report.issues],
        "stats": dict(report.stats),
    }


def issue_to_dict(issue: Mapping[str, Any]) -> dict[str, Any]:
    return dict(issue)


def soft_score_to_dict(score) -> dict[str, Any]:
    return {
        "score": score.score,
        "maxScore": score.max_score,
        "subscores": dict(score.subscores),
        "unmetPreferences": list(score.unmet_preferences),
    }


def validation_to_dict(report: ValidationReport) -> dict[str, Any]:
    return {
        "valid": report.valid,
        "hardViolationCount": report.hard_violation_count,
        "hardResults": [
            {
                "code": result.code,
                "ok": result.ok,
                "message": result.message,
                "affected": list(result.affected),
                "details": dict(result.details),
            }
            for result in report.hard_results
        ],
        "violations": [
            {
                "code": result.code,
                "message": result.message,
                "affected": list(result.affected),
            }
            for result in report.violations
        ],
        "softScore": soft_score_to_dict(report.soft),
    }


def guest_from_dict(payload: Mapping[str, Any]) -> Guest:
    """Rebuild a domain Guest from an API payload sent by the frontend."""

    return Guest(
        guest_id=str(payload["guest_id"]),
        name=str(payload["name"]),
        family_id=str(payload["family_id"]),
        rsvp=payload["rsvp"],
        guest_type=payload["guest_type"],
        guardian_id=payload.get("guardian_id") or None,
        accessibility_required=bool(payload.get("accessibility_required", False)),
        friend_group=payload.get("friend_group") or None,
        keep_apart_group=payload.get("keep_apart_group") or None,
        seating_preference=payload.get("seating_preference") or None,
    )


def guests_from_dicts(payloads: Iterable[Mapping[str, Any]]) -> tuple[Guest, ...]:
    return tuple(guest_from_dict(payload) for payload in payloads)


def plan_to_dict(plan: Plan) -> dict[str, Any]:
    return {
        "planId": plan.plan_id,
        "version": plan.version,
        "previousPlanId": plan.previous_plan_id,
        "guests": [guest_to_dict(guest) for guest in plan.guests],
        "tables": [asdict(table) for table in plan.tables],
        "assignments": dict(plan.assignments),
        "explanations": dict(plan.explanations),
    }


def move_validation_to_dict(result) -> dict[str, Any]:
    return {
        "ok": result.ok,
        "message": result.message,
        "hardResults": [
            {
                "code": item.code,
                "ok": item.ok,
                "message": item.message,
                "affected": list(item.affected),
                "details": dict(item.details),
            }
            for item in result.hard_results
        ],
        "violations": [
            {
                "code": item.code,
                "message": item.message,
                "affected": list(item.affected),
            }
            for item in result.violations
        ],
        "assignments": dict(result.proposed_context.assignments),
        "softScore": soft_score_to_dict(score_soft_preferences(result.proposed_context)),
    }


def reoptimization_to_dict(result: ReoptimizationResult) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "success": result.success,
        "diff": {
            "guestsAdded": list(result.guests_added),
            "guestsRemoved": list(result.guests_removed),
            "guestsChanged": list(result.guests_changed),
            "guestsMoved": list(result.guests_moved),
            "movedGuestIds": list(result.moved_guest_ids),
            "tablesAffected": list(result.tables_affected),
            "beforeSoftScore": result.before_soft_score,
            "afterSoftScore": result.after_soft_score,
            "hardViolations": (
                result.validation.hard_violation_count if result.validation else None
            ),
            "usedFallback": bool(result.stats.get("used_fallback", False)),
        },
        "stats": dict(result.stats),
    }
    if result.infeasibility_reason:
        payload["infeasibilityReason"] = result.infeasibility_reason
    if result.plan is not None and result.validation is not None:
        payload["plan"] = plan_to_dict(result.plan)
        payload["validation"] = validation_to_dict(result.validation)
    return payload
