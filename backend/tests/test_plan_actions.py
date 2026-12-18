from __future__ import annotations

import pytest

from adapters.schemas import plan_to_dict
from adapters.storage import InMemoryPlanStore
from handlers import (
    commit_move_handler,
    generate_plan,
    get_plan_handler,
    parse_and_store_upload,
    reoptimize_handler,
    restore_plan_handler,
    validate_move_handler,
)
from domain.models import RSVP
from domain.optimizer import OptimizerConfig


def _make_plan(store: InMemoryPlanStore, sample_csv: str, venue) -> dict:
    parse_and_store_upload(
        store,
        plan_id="plan-1",
        filename="sample_guests_400.csv",
        content=sample_csv,
    )
    store.save_venue(venue.venue_id, venue.tables)
    return generate_plan(
        store,
        plan_id="plan-1",
        venue_id=venue.venue_id,
        config=OptimizerConfig(local_search_time_budget_seconds=0.2),
    )


def test_get_plan_handler_returns_validated_plan(sample_csv: str, venue) -> None:
    store = InMemoryPlanStore()
    generated = _make_plan(store, sample_csv, venue)

    payload = get_plan_handler(store, "plan-1")

    assert payload["success"] is True
    assert payload["plan"]["planId"] == "plan-1"
    assert payload["validation"]["valid"] is True
    assert payload["metrics"]["assignedGuests"] == 350
    assert generated["metrics"]["softScore"] == payload["metrics"]["softScore"]


def test_move_validation_commit_and_restore(sample_csv: str, venue) -> None:
    store = InMemoryPlanStore()
    _make_plan(store, sample_csv, venue)
    current = get_plan_handler(store, "plan-1")
    snapshot = plan_to_dict(store.get_plan("plan-1"))

    assignments = current["plan"]["assignments"]
    guest_map = {guest["guest_id"]: guest for guest in current["plan"]["guests"]}
    table_map = {table["table_id"]: table for table in current["plan"]["tables"]}
    occupancy: dict[str, int] = {}
    for table_id in assignments.values():
        occupancy[table_id] = occupancy.get(table_id, 0) + 1

    invalid = validate_move_handler(
        store,
        "plan-1",
        guest_ids=["G005"],
        to_table_id=assignments["G006"],
    )
    assert invalid["ok"] is False
    assert any(item["code"] == "keep_apart" for item in invalid["violations"])

    valid_response = None
    for guest_id, guest in guest_map.items():
        if guest["rsvp"] != RSVP.CONFIRMED.value:
            continue
        if guest["accessibility_required"] or guest["guardian_id"]:
            continue
        if guest["keep_apart_group"] or guest["guest_type"] == "child":
            continue
        source = assignments[guest_id]
        for table in current["plan"]["tables"]:
            if table["table_id"] == source:
                continue
            if table["near_door"] or not table["accessible"]:
                continue
            if occupancy.get(table["table_id"], 0) >= table["capacity"]:
                continue
            response = validate_move_handler(
                store,
                "plan-1",
                guest_ids=[guest_id],
                to_table_id=table["table_id"],
            )
            if response["ok"]:
                valid_response = (guest_id, table["table_id"], response)
                break
        if valid_response:
            break

    assert valid_response is not None, "no valid move fixture found"
    guest_id, target, validation = valid_response
    committed = commit_move_handler(
        store, "plan-1", guest_ids=[guest_id], to_table_id=target
    )

    assert committed["success"] is True
    assert committed["plan"]["version"] == 2
    assert committed["plan"]["assignments"][guest_id] == target
    assert validation["softScore"]["score"] > 0

    restored = restore_plan_handler(store, "plan-1", snapshot)
    assert restored["success"] is True
    assert restored["plan"]["assignments"] == snapshot["assignments"]
    assert restored["plan"]["version"] == 3


def test_reoptimize_handler_updates_guests_and_plan(sample_csv: str, venue) -> None:
    store = InMemoryPlanStore()
    _make_plan(store, sample_csv, venue)
    current = get_plan_handler(store, "plan-1")

    guests = [dict(guest) for guest in current["plan"]["guests"]]
    for guest in guests:
        if guest["guest_id"] == "G010":
            guest["rsvp"] = RSVP.DECLINED.value

    payload = reoptimize_handler(
        store,
        "plan-1",
        venue_id=venue.venue_id,
        updated_guests=guests,
        config=OptimizerConfig(local_search_time_budget_seconds=0.2),
    )

    assert payload["success"] is True
    assert payload["validation"]["valid"] is True
    assert payload["diff"]["guestsRemoved"] == ["G010"]
    assert "G010" not in payload["plan"]["assignments"]
    assert payload["metrics"]["hardViolations"] == 0
    assert store.get_plan("plan-1").version == 2
