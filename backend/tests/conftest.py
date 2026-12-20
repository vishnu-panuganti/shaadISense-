from __future__ import annotations

from pathlib import Path

import pytest

from domain.models import Guest, GuestType, RSVP, Table
from domain.venue import load_venue

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(__file__).resolve().parent / "data"
VENUE_PATH = ROOT / "data" / "venue_winter_hall.json"


@pytest.fixture()
def venue():
    return load_venue(VENUE_PATH)


@pytest.fixture()
def sample_csv() -> str:
    return (DATA_DIR / "sample_guests_400.csv").read_text(encoding="utf-8")


def make_guest(
    guest_id: str,
    *,
    family_id: str = "F01",
    rsvp: RSVP = RSVP.CONFIRMED,
    guest_type: GuestType = GuestType.ADULT,
    guardian_id: str | None = None,
    accessibility_required: bool = False,
    friend_group: str | None = None,
    keep_apart_group: str | None = None,
    seating_preference: str | None = None,
) -> Guest:
    return Guest(
        guest_id=guest_id,
        name=f"Guest {guest_id}",
        family_id=family_id,
        rsvp=rsvp,
        guest_type=guest_type,
        guardian_id=guardian_id,
        accessibility_required=accessibility_required,
        friend_group=friend_group,
        keep_apart_group=keep_apart_group,
        seating_preference=seating_preference,
    )


def make_table(
    table_id: str,
    *,
    capacity: int = 4,
    warmth_score: int = 5,
    near_door: bool = False,
    accessible: bool = False,
    position_x: float = 0,
    position_z: float = 0,
    accessible_route: bool = True,
    emergency_route_access: bool = True,
) -> Table:
    return Table(
        table_id=table_id,
        capacity=capacity,
        position_x=position_x,
        position_z=position_z,
        warmth_score=warmth_score,
        near_door=near_door,
        accessible=accessible,
        accessible_route=accessible_route,
        emergency_route_access=emergency_route_access,
    )
