"""Framework-free request router used by the local development server.

The router calls the exact same handlers that will sit behind API Gateway and
Lambda on Day 4. No web framework is needed for local development.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from adapters.storage import InMemoryPlanStore, PlanStore, StorageError
from domain.optimizer import OptimizerConfig
from domain.venue import load_venue
from handlers import (
    commit_move_handler,
    generate_plan,
    get_plan_handler,
    parse_and_store_upload,
    reoptimize_handler,
    restore_plan_handler,
    validate_move_handler,
)

ROOT = Path(__file__).resolve().parents[3]
VENUE_PATH = ROOT / "data" / "venue_winter_hall.json"
SAMPLE_CSV_PATH = (
    ROOT / "backend" / "tests" / "data" / "sample_guests_400.csv"
)
DEFAULT_PLAN_ID = "demo-plan"


class ApiError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def _required(payload: dict[str, Any], key: str) -> Any:
    if key not in payload or payload[key] in (None, ""):
        raise ApiError(400, f"Missing required field: {key}")
    return payload[key]


def _config_from(payload: dict[str, Any]) -> OptimizerConfig | None:
    if "localSearchTimeBudgetSeconds" not in payload:
        return None
    try:
        budget = float(payload["localSearchTimeBudgetSeconds"])
    except (TypeError, ValueError) as exc:
        raise ApiError(400, "localSearchTimeBudgetSeconds must be a number") from exc
    return OptimizerConfig(
        local_search_time_budget_seconds=max(0.0, min(budget, 10.0)),
        max_iterations=10000,
    )


class ApiRouter:
    def __init__(self, store: PlanStore | None = None) -> None:
        self.store = store or InMemoryPlanStore()
        self.venue = load_venue(VENUE_PATH)
        self.store.save_venue(self.venue.venue_id, self.venue.tables)

    def handle(
        self, method: str, path: str, body: dict[str, Any] | None = None
    ) -> tuple[int, Any]:
        try:
            return self._route(method.upper(), unquote(urlsplit(path).path), body or {})
        except ApiError as exc:
            return exc.status, {"success": False, "error": exc.message}
        except StorageError as exc:
            return 404, {"success": False, "error": str(exc)}
        except (KeyError, TypeError, ValueError) as exc:
            return 400, {"success": False, "error": str(exc)}
        except Exception as exc:  # noqa: BLE001 - local dev server must stay up
            return 500, {"success": False, "error": f"Internal error: {exc}"}

    def _route(
        self, method: str, path: str, body: dict[str, Any]
    ) -> tuple[int, Any]:
        if method == "GET" and path == "/api/health":
            return 200, {"status": "ok", "venueId": self.venue.venue_id}

        if method == "GET" and path == "/api/venue":
            return 200, {
                "venueId": self.venue.venue_id,
                "name": self.venue.name,
                "description": self.venue.description,
                "tables": [asdict(table) for table in self.venue.tables],
            }

        if method == "GET" and path == "/api/sample-csv":
            return 200, {
                "filename": "sample_guests_400.csv",
                "content": SAMPLE_CSV_PATH.read_text(encoding="utf-8"),
            }

        if method == "POST" and path == "/api/upload":
            plan_id = str(body.get("planId") or DEFAULT_PLAN_ID)
            filename = str(_required(body, "filename"))
            content = str(_required(body, "content"))
            result = parse_and_store_upload(
                self.store, plan_id=plan_id, filename=filename, content=content
            )
            return 200, result

        if method == "POST" and path == "/api/plans/generate":
            plan_id = str(body.get("planId") or DEFAULT_PLAN_ID)
            result = generate_plan(
                self.store,
                plan_id=plan_id,
                venue_id=str(body.get("venueId") or self.venue.venue_id),
                config=_config_from(body),
            )
            return 200 if result.get("success") else 422, result

        plan_prefix = "/api/plans/"
        if not path.startswith(plan_prefix):
            return 404, {"success": False, "error": f"Unknown route: {path}"}

        remainder = path[len(plan_prefix) :]
        plan_id, _, action = remainder.partition("/")
        plan_id = plan_id.strip("/")

        if method == "GET" and not action:
            return 200, get_plan_handler(self.store, plan_id)

        if method == "POST" and action == "validate-move":
            return 200, validate_move_handler(
                self.store,
                plan_id,
                guest_ids=tuple(str(value) for value in _required(body, "guestIds")),
                to_table_id=str(_required(body, "toTableId")),
                from_table_id=body.get("fromTableId"),
                swap_with_guest_ids=tuple(
                    str(value) for value in body.get("swapWithGuestIds", [])
                ),
            )

        if method == "POST" and action == "commit-move":
            return 200, commit_move_handler(
                self.store,
                plan_id,
                guest_ids=tuple(str(value) for value in _required(body, "guestIds")),
                to_table_id=str(_required(body, "toTableId")),
                from_table_id=body.get("fromTableId"),
                swap_with_guest_ids=tuple(
                    str(value) for value in body.get("swapWithGuestIds", [])
                ),
            )

        if method == "POST" and action == "restore":
            return 200, restore_plan_handler(
                self.store, plan_id, _required(body, "snapshot")
            )

        if method == "POST" and action == "reoptimize":
            result = reoptimize_handler(
                self.store,
                plan_id,
                venue_id=body.get("venueId"),
                updated_guests=body.get("guests"),
                config=_config_from(body),
            )
            return 200 if result.get("success") else 422, result

        return 404, {"success": False, "error": f"Unknown route: {path}"}
