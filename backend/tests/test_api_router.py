from __future__ import annotations

from api.router import ApiRouter
from domain.models import RSVP


def test_router_supports_full_local_workflow(sample_csv: str) -> None:
    router = ApiRouter()

    status, venue = router.handle("GET", "/api/venue")
    assert status == 200
    assert len(venue["tables"]) == 40

    status, sample = router.handle("GET", "/api/sample-csv")
    assert status == 200
    assert sample["filename"].endswith(".csv")

    status, upload = router.handle(
        "POST",
        "/api/upload",
        {"planId": "demo-plan", "filename": "guests.csv", "content": sample_csv},
    )
    assert status == 200
    assert upload["ok"] is True
    assert upload["stats"]["confirmed"] == 350

    status, generated = router.handle(
        "POST",
        "/api/plans/generate",
        {"planId": "demo-plan", "localSearchTimeBudgetSeconds": 0.2},
    )
    assert status == 200
    assert generated["success"] is True
    assert generated["validation"]["hardViolationCount"] == 0

    status, plan = router.handle("GET", "/api/plans/demo-plan")
    assert status == 200
    assert plan["metrics"]["assignedGuests"] == 350

    assignments = plan["plan"]["assignments"]
    status, invalid = router.handle(
        "POST",
        "/api/plans/demo-plan/validate-move",
        {"guestIds": ["G005"], "toTableId": assignments["G006"]},
    )
    assert status == 200
    assert invalid["ok"] is False
    assert any(item["code"] == "keep_apart" for item in invalid["violations"])

    guests = [dict(guest) for guest in plan["plan"]["guests"]]
    for guest in guests:
        if guest["guest_id"] == "G011":
            guest["rsvp"] = RSVP.DECLINED.value

    status, repaired = router.handle(
        "POST",
        "/api/plans/demo-plan/reoptimize",
        {"guests": guests, "localSearchTimeBudgetSeconds": 0.2},
    )
    assert status == 200
    assert repaired["success"] is True
    assert repaired["diff"]["guestsRemoved"] == ["G011"]
    assert repaired["validation"]["hardViolationCount"] == 0
