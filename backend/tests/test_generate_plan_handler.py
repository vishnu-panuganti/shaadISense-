from __future__ import annotations

import pytest

from adapters.storage import InMemoryPlanStore, StorageError
from conftest import DATA_DIR
from domain.models import RSVP
from domain.optimizer import OptimizerConfig
from handlers import generate_plan, parse_and_store_upload


def test_generate_plan_handler_optimises_validates_and_persists(
    sample_csv: str, venue
) -> None:
    store = InMemoryPlanStore()
    parse_and_store_upload(
        store,
        plan_id="plan-1",
        filename="sample_guests_400.csv",
        content=sample_csv,
    )
    store.save_venue(venue.venue_id, venue.tables)

    payload = generate_plan(
        store,
        plan_id="plan-1",
        venue_id=venue.venue_id,
        config=OptimizerConfig(local_search_time_budget_seconds=0.2),
    )

    assert payload["success"] is True
    assert payload["planId"] == "plan-1"
    assert payload["validation"]["valid"] is True
    assert payload["validation"]["hardViolationCount"] == 0
    assert payload["metrics"]["confirmedGuests"] == 350
    assert payload["metrics"]["assignedGuests"] == 350
    assert payload["metrics"]["tablesUsed"] == 40
    assert payload["metrics"]["hardViolations"] == 0
    assert payload["metrics"]["guestsMoved"] == 0
    assert payload["metrics"]["unmetPreferences"] == list(
        payload["validation"]["softScore"]["unmetPreferences"]
    )
    assert len(payload["explanations"]) == 350

    stored = store.get_plan("plan-1")
    assert stored.version == 1
    assert len(stored.assignments) == 350
    assert all(
        guest.rsvp is not RSVP.CONFIRMED or guest.guest_id in stored.assignments
        for guest in stored.guests
    )


def test_generate_plan_handler_returns_infeasibility_without_persisting(venue) -> None:
    store = InMemoryPlanStore()
    invalid_csv = (DATA_DIR / "infeasible_accessibility.csv").read_text(encoding="utf-8")
    parse_and_store_upload(
        store,
        plan_id="plan-infeasible",
        filename="infeasible_accessibility.csv",
        content=invalid_csv,
    )
    store.save_venue(venue.venue_id, venue.tables)

    payload = generate_plan(
        store,
        plan_id="plan-infeasible",
        venue_id=venue.venue_id,
        config=OptimizerConfig(enable_local_search=False),
    )

    assert payload["success"] is False
    assert payload["infeasibilityReason"] == (
        "No valid seating arrangement exists: the number of guests requiring "
        "accessible seating exceeds the available accessible capacity."
    )
    assert "plan" not in payload
    with pytest.raises(StorageError):
        store.get_plan("plan-infeasible")
