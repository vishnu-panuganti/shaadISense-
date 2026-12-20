"""Loaders for the fixed winter wedding venue template."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from .models import Table, Venue


def _as_bool(value: Any, *, field: str, table_id: str) -> bool:
    if isinstance(value, bool):
        return value
    token = str(value).strip().lower()
    if token in {"true", "yes", "y", "1"}:
        return True
    if token in {"false", "no", "n", "0", ""}:
        return False
    raise ValueError(f"table {table_id}: {field} must be boolean, got {value!r}")


def parse_venue(payload: Mapping[str, Any]) -> Venue:
    """Convert venue JSON into strongly typed models."""

    try:
        venue_id = str(payload["venue_id"])
        name = str(payload["name"])
        raw_tables = payload["tables"]
    except KeyError as exc:
        raise ValueError(f"venue JSON is missing required key: {exc.args[0]}") from exc

    tables: list[Table] = []
    seen: set[str] = set()
    positions: dict[tuple[float, float], str] = {}
    for raw in raw_tables:
        table_id = str(raw["table_id"]).strip()
        if table_id in seen:
            raise ValueError(f"duplicate table_id in venue: {table_id}")
        seen.add(table_id)
        position = (float(raw["position_x"]), float(raw["position_z"]))
        if position in positions:
            raise ValueError(
                f"tables {positions[position]} and {table_id} share position {position}"
            )
        positions[position] = table_id
        tables.append(
            Table(
                table_id=table_id,
                capacity=int(raw["capacity"]),
                position_x=position[0],
                position_z=position[1],
                warmth_score=int(raw["warmth_score"]),
                near_door=_as_bool(raw["near_door"], field="near_door", table_id=table_id),
                accessible=_as_bool(raw["accessible"], field="accessible", table_id=table_id),
                accessible_route=_as_bool(
                    raw.get("accessible_route", True),
                    field="accessible_route",
                    table_id=table_id,
                ),
                emergency_route_access=_as_bool(
                    raw.get("emergency_route_access", True),
                    field="emergency_route_access",
                    table_id=table_id,
                ),
            )
        )

    return Venue(
        venue_id=venue_id,
        name=name,
        tables=tuple(tables),
        description=str(payload.get("description", "")),
    )


def load_venue(path: str | Path) -> Venue:
    with Path(path).open("r", encoding="utf-8") as handle:
        return parse_venue(json.load(handle))
