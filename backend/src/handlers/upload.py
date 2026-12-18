"""CSV upload handler scaffold.

The pure function below uses the `PlanStore` interface so the same domain path
works with the Day 1 in-memory adapter and the Day 4 S3/DynamoDB adapters.
"""

from __future__ import annotations

from typing import Any, Mapping

from adapters.schemas import normalization_to_dict
from adapters.storage import PlanStore
from domain.normalize import normalize_csv


def parse_and_store_upload(
    store: PlanStore,
    *,
    plan_id: str,
    filename: str,
    content: str,
) -> dict[str, Any]:
    """Store the raw CSV, normalise it, and persist guests only when valid."""

    store.save_csv(plan_id, filename, content)
    report = normalize_csv(content, source_name=filename)

    if report.ok:
        store.save_guests(plan_id, report.guests)

    payload = normalization_to_dict(report)
    payload["plan_id"] = plan_id
    payload["raw_csv_uri"] = f"memory://uploads/{plan_id}/{filename}"
    payload["planId"] = plan_id
    payload["rawCsvUri"] = payload["raw_csv_uri"]
    return payload
