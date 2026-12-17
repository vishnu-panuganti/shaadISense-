from __future__ import annotations

import pytest

from adapters.storage import InMemoryPlanStore, StorageError
from handlers.upload import parse_and_store_upload


def test_valid_upload_stores_raw_csv_and_guests(sample_csv: str) -> None:
    store = InMemoryPlanStore()

    result = parse_and_store_upload(
        store,
        plan_id="plan-1",
        filename="sample_guests_400.csv",
        content=sample_csv,
    )

    assert result["ok"] is True
    assert result["plan_id"] == "plan-1"
    assert result["raw_csv_uri"] == "memory://uploads/plan-1/sample_guests_400.csv"
    assert len(result["guests"]) == 400
    assert len(store.get_guests("plan-1")) == 400
    assert store.get_csv("plan-1", "sample_guests_400.csv") == sample_csv


def test_invalid_upload_keeps_raw_csv_but_does_not_store_guests() -> None:
    store = InMemoryPlanStore()
    invalid_csv = (
        "guest_id,name,family_id,rsvp,guest_type\n"
        "G001,Ravi,F01,confirmed,adult\n"
        "G002,Priya,F01,not-a-rsvp,adult\n"
    )

    result = parse_and_store_upload(
        store,
        plan_id="plan-2",
        filename="invalid.csv",
        content=invalid_csv,
    )

    assert result["ok"] is False
    assert any(issue["code"] == "invalid_rsvp" for issue in result["issues"])
    assert store.get_csv("plan-2", "invalid.csv") == invalid_csv
    with pytest.raises(StorageError):
        store.get_guests("plan-2")
