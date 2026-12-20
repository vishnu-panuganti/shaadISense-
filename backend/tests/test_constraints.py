from __future__ import annotations

from conftest import make_guest, make_table
from domain.constraints import (
    score_soft_preferences,
    validate_hard,
    validate_move,
    validate_proposed_assignment,
)
from domain.models import (
    Guest,
    GuestType,
    PlanContext,
    ProposedMove,
    RSVP,
    Table,
    build_context,
)
from domain.validator import validate_plan


def small_context() -> PlanContext:
    guests: tuple[Guest, ...] = (
        make_guest(
            "G1",
            family_id="F01",
            guest_type=GuestType.ELDERLY,
            accessibility_required=True,
            friend_group="FR01",
            keep_apart_group="KA01",
            seating_preference="warm; with_family",
        ),
        make_guest("G2", family_id="F01", friend_group="FR01"),
        make_guest("G3", family_id="F01", guest_type=GuestType.CHILD, guardian_id="G2"),
        make_guest("G4", family_id="F02", keep_apart_group="KA01"),
        make_guest("G5", family_id="F01", rsvp=RSVP.DECLINED),
    )
    tables: tuple[Table, ...] = (
        make_table("T01", capacity=4, warmth_score=9, accessible=True),
        make_table("T02", capacity=2, warmth_score=3, near_door=True),
        make_table("T03", capacity=1, warmth_score=8, accessible=True),
    )
    assignments = {"G1": "T01", "G2": "T01", "G3": "T01", "G4": "T03"}
    return build_context(guests, tables, assignments)


def codes(results) -> dict[str, object]:
    return {result.code: result for result in results}


def with_assignments(ctx: PlanContext, updates: dict[str, str], *, guests=None) -> PlanContext:
    assignments = dict(ctx.assignments)
    assignments.update(updates)
    return build_context(guests or ctx.guests, ctx.tables, assignments)


def test_valid_context_passes_every_hard_rule() -> None:
    ctx = small_context()
    results = validate_hard(ctx)

    assert all(result.ok for result in results), [result.message for result in results if not result.ok]
    assert len(results) == 8


def test_soft_score_is_weighted_and_explainable() -> None:
    report = validate_plan(small_context())

    assert report.valid
    assert report.hard_violation_count == 0
    assert report.soft.score == 97.6
    assert report.soft.subscores["elderly_warmth"] == 0.9
    assert report.soft.subscores["family_grouping"] == 1.0
    assert report.soft.subscores["preference_satisfaction"] == 1.0
    assert report.soft.subscores["stability"] == 1.0
    assert report.soft.subscores["relationship_proximity"] == 1.0
    assert report.soft.unmet_preferences == ()


def test_unique_assignment_violation() -> None:
    ctx = small_context()
    result = codes(validate_hard(with_assignments(ctx, {"G1": ""})))["unique_assignment"]
    assert not result.ok
    assert "G1" in result.message


def test_table_capacity_violation() -> None:
    ctx = small_context()
    extra_guest = make_guest("G6", family_id="F03")
    proposed = with_assignments(ctx, {"G6": "T03"}, guests=(*ctx.guests, extra_guest))
    result = codes(validate_hard(proposed))["table_capacity"]

    assert not result.ok
    assert "2/1" in result.message
    assert result.details["breaches"][0]["table_id"] == "T03"


def test_accessibility_violation() -> None:
    ctx = small_context()
    result = codes(validate_hard(with_assignments(ctx, {"G1": "T02"})))["accessibility"]

    assert not result.ok
    assert "accessible" in result.message.lower()
    assert "G1" in result.affected


def test_keep_apart_violation() -> None:
    ctx = small_context()
    result = codes(validate_hard(with_assignments(ctx, {"G4": "T01"})))["keep_apart"]

    assert not result.ok
    assert "separate tables" in result.message
    assert set(result.affected) == {"G1", "G4"}


def test_child_guardian_violation() -> None:
    ctx = small_context()
    result = codes(validate_hard(with_assignments(ctx, {"G3": "T02"})))["child_guardian"]

    assert not result.ok
    assert "guardian" in result.message.lower()
    assert "G3" in result.affected


def test_venue_feasibility_rejects_blocked_emergency_route() -> None:
    ctx = small_context()
    tables = (
        make_table("T01", capacity=4, warmth_score=9, accessible=True),
        make_table("T02", capacity=2, warmth_score=3, near_door=True),
        make_table(
            "T03", capacity=1, warmth_score=8, accessible=True, emergency_route_access=False
        ),
    )
    blocked = build_context(ctx.guests, tables, ctx.assignments)
    result = codes(validate_hard(blocked))["venue_feasibility"]

    assert not result.ok
    assert "T03" in result.message
    assert "G4" in result.affected


def test_stability_subscore_measures_unchanged_assignments() -> None:
    ctx = small_context()
    previous = {"G1": "T02", "G2": "T01", "G3": "T01", "G4": "T03"}
    result = score_soft_preferences(ctx, previous_assignments=previous)

    assert result.subscores["stability"] == 0.75
    assert 0.0 <= result.score <= result.max_score


def test_rsvp_eligibility_violation() -> None:
    ctx = small_context()
    result = codes(validate_hard(with_assignments(ctx, {"G5": "T02"})))["rsvp_eligibility"]

    assert not result.ok
    assert "declined" in result.message.lower()


def test_assignment_reference_violation() -> None:
    ctx = small_context()
    result = codes(validate_hard(with_assignments(ctx, {"G1": "T99", "G404": "T01"})))["assignment_reference"]

    assert not result.ok
    assert "T99" in result.message
    assert "G404" in result.message


def test_valid_move_is_accepted_without_mutating_original() -> None:
    ctx = small_context()
    move = ProposedMove(guest_ids=("G4",), from_table_id="T03", to_table_id="T02")

    result = validate_move(ctx, move)

    assert result.ok
    assert result.violations == ()
    assert result.proposed_context.assignments["G4"] == "T02"
    assert ctx.assignments["G4"] == "T03"


def test_invalid_keep_apart_move_is_rejected_with_explanation() -> None:
    ctx = small_context()
    move = ProposedMove(guest_ids=("G4",), from_table_id="T03", to_table_id="T01")

    result = validate_move(ctx, move)

    assert not result.ok
    assert result.message == next(violation.message for violation in result.violations)
    assert "separate tables" in result.message


def test_invalid_child_move_is_rejected() -> None:
    ctx = small_context()
    move = ProposedMove(guest_ids=("G3",), from_table_id="T01", to_table_id="T02")

    result = validate_move(ctx, move)

    assert not result.ok
    assert any(violation.code == "child_guardian" for violation in result.violations)


def test_swap_move_is_validated_with_same_rules() -> None:
    ctx = small_context()
    move = ProposedMove(
        guest_ids=("G1",),
        from_table_id="T01",
        to_table_id="T03",
        swap_with_guest_ids=("G4",),
    )

    result = validate_move(ctx, move)

    assert result.ok, [violation.message for violation in result.violations]
    assert result.proposed_context.assignments["G1"] == "T03"
    assert result.proposed_context.assignments["G4"] == "T01"


def test_single_proposed_assignment_helper_uses_same_rules() -> None:
    ctx = small_context()

    valid = validate_proposed_assignment(ctx, "G4", "T02")
    invalid = validate_proposed_assignment(ctx, "G4", "T01")

    assert valid.ok
    assert not invalid.ok
    assert any(violation.code == "keep_apart" for violation in invalid.violations)
