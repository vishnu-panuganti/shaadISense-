from __future__ import annotations

import pytest

from conftest import make_guest, make_table
from domain.models import Plan, build_context
from adapters.storage import InMemoryPlanStore, StorageError


def test_in_memory_store_round_trips_all_records() -> None:
    store = InMemoryPlanStore()
    guests = (make_guest("G1"), make_guest("G2"))
    tables = (make_table("T01"), make_table("T02"))

    uri = store.save_csv("plan-1", "guests.csv", "guest_id,name\nG1,Ravi\n")
    store.save_guests("plan-1", guests)
    store.save_venue("winter_banquet_hall_v1", tables)

    plan = Plan(
        plan_id="plan-1",
        guests=guests,
        tables=tables,
        assignments={"G1": "T01", "G2": "T02"},
        explanations={"G1": "Warm table"},
        version=1,
    )
    store.save_plan(plan)

    assert uri == "memory://uploads/plan-1/guests.csv"
    assert store.get_csv("plan-1", "guests.csv").startswith("guest_id,name")
    assert store.get_guests("plan-1") == guests
    assert store.get_venue("winter_banquet_hall_v1") == tables
    loaded = store.get_plan("plan-1")
    assert loaded.assignments == plan.assignments
    assert loaded.explanations == plan.explanations

    loaded.assignments["G1"] = "T02"
    assert store.get_plan("plan-1").assignments["G1"] == "T01"


def test_store_tracks_plan_versions() -> None:
    store = InMemoryPlanStore()
    guests = (make_guest("G1"),)
    tables = (make_table("T01"),)

    for version in (1, 2, 3):
        store.save_plan(
            Plan(
                plan_id="plan-1",
                guests=guests,
                tables=tables,
                assignments={"G1": "T01"},
                version=version,
            )
        )

    assert store.list_plan_versions("plan-1") == (1, 2, 3)
    assert store.get_plan("plan-1").version == 3
    assert store.get_plan("plan-1", version=2).version == 2


def test_missing_records_raise_storage_error() -> None:
    store = InMemoryPlanStore()

    with pytest.raises(StorageError):
        store.get_guests("missing")
    with pytest.raises(StorageError):
        store.get_venue("missing")
    with pytest.raises(StorageError):
        store.get_plan("missing")
    with pytest.raises(StorageError):
        store.get_csv("missing", "guests.csv")
