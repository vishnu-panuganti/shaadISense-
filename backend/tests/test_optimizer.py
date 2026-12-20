from __future__ import annotations

from conftest import DATA_DIR
from domain.models import GuestType, RSVP
from domain.normalize import normalize_csv
from domain.optimizer import OptimizerConfig, build_assignment_units, optimize
from domain.validator import validate_plan


def _normal(path) -> tuple:
    return normalize_csv(path.read_text(encoding="utf-8")).guests


def test_optimizer_generates_valid_plan_for_400_guest_dataset(sample_csv: str, venue) -> None:
    report = normalize_csv(sample_csv, source_name="sample_guests_400.csv")
    result = optimize(
        report.guests,
        venue.tables,
        plan_id="plan-1",
        config=OptimizerConfig(local_search_time_budget_seconds=0.2),
    )

    assert result.success, result.infeasibility_reason
    assert result.plan is not None
    assert result.validation is not None
    assert result.validation.valid
    assert result.validation.hard_violation_count == 0
    assert len(result.plan.assignments) == 350
    assert result.stats["tables_used"] == 40
    assert result.soft_score is not None
    assert 0 < result.soft_score.score <= 100
    assert result.explanations
    assert result.stats["solver"] == "cp-sat"
    assert result.stats["solverStatus"] in {"OPTIMAL", "FEASIBLE"}


def test_plan_respects_relationships_accessibility_and_rsvp(sample_csv: str, venue) -> None:
    report = normalize_csv(sample_csv)
    result = optimize(
        report.guests,
        venue.tables,
        config=OptimizerConfig(local_search_time_budget_seconds=0.2),
    )
    plan = result.plan
    assert plan is not None

    assignments = plan.assignments
    guest_map = {guest.guest_id: guest for guest in plan.guests}
    table_map = {table.table_id: table for table in plan.tables}

    assert assignments["G005"] != assignments["G006"]
    assert assignments["G105"] != assignments["G106"]
    assert assignments["G205"] != assignments["G207"]
    assert assignments["G305"] != assignments["G308"]

    assert assignments["G003"] == assignments["G002"]

    for guest in plan.guests:
        if guest.accessibility_required and guest.requires_seat:
            assert table_map[assignments[guest.guest_id]].accessible
        if guest.rsvp is not RSVP.CONFIRMED:
            assert guest.guest_id not in assignments

    revalidated = validate_plan(plan.to_context())
    assert revalidated.valid
    assert revalidated.hard_violation_count == 0


def test_explanations_are_rule_derived(sample_csv: str, venue) -> None:
    report = normalize_csv(sample_csv)
    result = optimize(
        report.guests,
        venue.tables,
        config=OptimizerConfig(local_search_time_budget_seconds=0.2),
    )

    explanations = result.explanations
    assert "warmth" in explanations["G001"].lower()
    assert "guardian" in explanations["G003"].lower()
    assert "accessible" in explanations["G003"].lower()
    assert "keep-apart" in explanations["G005"].lower()
    assert "family" in explanations["G005"].lower()


def test_assignment_units_separate_keep_apart_and_bundle_guardians(
    sample_csv: str, venue
) -> None:
    guests = normalize_csv(sample_csv).guests
    units = build_assignment_units(guests, venue.tables)

    for unit in units:
        keep_apart_groups = [
            guest.keep_apart_group for guest in unit.guests if guest.keep_apart_group
        ]
        assert len(keep_apart_groups) == len(set(keep_apart_groups))

    guardian_unit = next(unit for unit in units if "G002" in unit.guest_ids)
    assert "G003" in guardian_unit.guest_ids
    assert guardian_unit.kind == "guardian_bundle"


def test_local_search_never_reduces_soft_score(sample_csv: str, venue) -> None:
    guests = normalize_csv(sample_csv).guests
    without_search = optimize(
        guests,
        venue.tables,
        config=OptimizerConfig(enable_local_search=False),
    )
    with_search = optimize(
        guests,
        venue.tables,
        config=OptimizerConfig(
            local_search_time_budget_seconds=2.0,
            max_iterations=10000,
        ),
    )

    assert with_search.success and without_search.success
    assert with_search.soft_score is not None and without_search.soft_score is not None
    assert with_search.soft_score.score >= without_search.soft_score.score
    assert (
        with_search.stats["score_after_local_search"]
        >= with_search.stats["score_before_local_search"]
    )


def test_optimizer_detects_over_capacity(venue) -> None:
    guests = _normal(DATA_DIR / "infeasible_capacity.csv")
    result = optimize(
        guests,
        venue.tables,
        config=OptimizerConfig(enable_local_search=False),
    )

    assert not result.success
    assert result.plan is None
    assert result.infeasibility_reason is not None
    assert "exceed total table capacity" in result.infeasibility_reason
    assert result.infeasibility_details["confirmed_guests"] == 450
    assert result.infeasibility_details["total_capacity"] == 408


def test_optimizer_detects_accessibility_infeasibility(venue) -> None:
    guests = _normal(DATA_DIR / "infeasible_accessibility.csv")
    result = optimize(
        guests,
        venue.tables,
        config=OptimizerConfig(enable_local_search=False),
    )

    assert not result.success
    assert result.infeasibility_reason == (
        "No valid seating arrangement exists: the number of guests requiring "
        "accessible seating exceeds the available accessible capacity."
    )
    assert result.infeasibility_details["accessible_guests"] == 160
    assert result.infeasibility_details["accessible_capacity"] == 150


def test_optimizer_rejects_child_with_unseated_guardian(venue) -> None:
    guests = _normal(DATA_DIR / "invalid_guests.csv")
    result = optimize(
        guests,
        venue.tables,
        config=OptimizerConfig(enable_local_search=False),
    )

    assert not result.success
    assert "guardian" in (result.infeasibility_reason or "").lower()
