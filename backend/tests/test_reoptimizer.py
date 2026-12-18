from __future__ import annotations

from dataclasses import replace

from conftest import make_guest, make_table
from domain.models import RSVP
from domain.optimizer import OptimizerConfig, optimize
from domain.reoptimizer import reoptimize
from domain.validator import validate_saved_plan


def _initial_plan(guests, tables):
    result = optimize(
        guests, tables, plan_id="plan-1", config=OptimizerConfig(enable_local_search=False)
    )
    assert result.success, result.infeasibility_reason
    assert result.plan is not None
    return result.plan


def test_reoptimize_removes_declined_guest_without_moving_others() -> None:
    tables = (make_table("T1", capacity=4, accessible=True), make_table("T2", capacity=4))
    guests = tuple(
        make_guest(guest_id, family_id="F01") for guest_id in ("G1", "G2", "G3")
    )
    plan = _initial_plan(guests, tables)

    updated = tuple(
        replace(guest, rsvp=RSVP.DECLINED) if guest.guest_id == "G2" else guest
        for guest in guests
    )
    result = reoptimize(plan, updated, tables)

    assert result.success, result.infeasibility_reason
    assert result.validation is not None and result.validation.valid
    assert result.guests_removed == ("G2",)
    assert "G2" not in result.plan.assignments
    assert result.plan.assignments["G1"] == plan.assignments["G1"]
    assert result.plan.assignments["G3"] == plan.assignments["G3"]
    assert result.guests_moved == ()


def test_reoptimize_places_added_guest_without_moving_others() -> None:
    tables = (make_table("T1", capacity=4), make_table("T2", capacity=4))
    guests = (make_guest("G1"), make_guest("G2"))
    plan = _initial_plan(guests, tables)

    updated = (*guests, make_guest("G3"))
    result = reoptimize(plan, updated, tables)

    assert result.success, result.infeasibility_reason
    assert result.plan is not None
    assert result.guests_added == ("G3",)
    assert result.guests_moved == ()
    assert result.plan.assignments["G1"] == plan.assignments["G1"]
    assert result.plan.assignments["G2"] == plan.assignments["G2"]
    assert validate_saved_plan(result.plan).valid


def test_reoptimize_displaces_one_neighbour_when_accessible_table_is_full() -> None:
    tables = (
        make_table("T1", capacity=2, accessible=True),
        make_table("T2", capacity=2),
        make_table("T3", capacity=2),
    )
    guests = (
        make_guest("G1", family_id="F01"),
        make_guest("G2", family_id="F01"),
        make_guest("G3", family_id="F02"),
        make_guest("G4", family_id="F02"),
    )
    plan = _initial_plan(guests, tables)
    assert plan.assignments["G1"] == "T1"
    assert plan.assignments["G3"] == "T2"

    updated = (*guests, make_guest("G5", family_id="F03", accessibility_required=True))
    result = reoptimize(plan, updated, tables)

    assert result.success, result.infeasibility_reason
    assert result.plan is not None
    assert result.validation is not None and result.validation.valid
    assert result.plan.assignments["G5"] == "T1"
    assert len(result.guests_moved) == 1
    assert validate_saved_plan(result.plan).valid


def test_reoptimize_rejects_child_with_declined_guardian() -> None:
    tables = (make_table("T1", capacity=4, accessible=True), make_table("T2", capacity=4))
    guests = (
        make_guest("G1"),
        make_guest("G2", guest_type="child", guardian_id="G1"),
        make_guest("G3"),
    )
    plan = _initial_plan(guests, tables)

    updated = tuple(
        replace(guest, rsvp=RSVP.DECLINED) if guest.guest_id == "G1" else guest
        for guest in guests
    )
    result = reoptimize(plan, updated, tables)

    assert not result.success
    assert result.plan is None
    assert "guardian" in (result.infeasibility_reason or "").lower()


def test_reoptimize_preserves_accessibility_for_new_wheelchair_guest() -> None:
    tables = (
        make_table("T1", capacity=2, accessible=True),
        make_table("T2", capacity=2),
        make_table("T3", capacity=1, accessible=True),
    )
    guests = (make_guest("G1"), make_guest("G2"))
    plan = _initial_plan(guests, tables)

    updated = (
        *guests,
        make_guest("G3", accessibility_required=True),
    )
    result = reoptimize(plan, updated, tables)

    assert result.success, result.infeasibility_reason
    assert result.plan is not None
    assert tables[0].accessible or tables[2].accessible
    assert result.plan.assignments["G3"] in {
        table.table_id for table in tables if table.accessible
    }
    assert validate_saved_plan(result.plan).valid


def test_reoptimize_uses_full_fallback_when_repair_cannot_place(monkeypatch) -> None:
    import domain.reoptimizer as reoptimizer_module

    tables = tuple(make_table(f"T{i:02d}", capacity=4) for i in range(1, 4))
    guests = tuple(make_guest(f"G{i}", family_id=f"F{i}") for i in range(1, 7))
    plan = _initial_plan(guests, tables)
    updated = (*guests, make_guest("G7", family_id="F7"))

    monkeypatch.setattr(
        reoptimizer_module,
        "_find_placement",
        lambda *args, **kwargs: None,
    )
    result = reoptimize(plan, updated, tables)

    assert result.success, result.infeasibility_reason
    assert result.plan is not None
    assert result.stats["used_fallback"] is True
    assert validate_saved_plan(result.plan).valid
