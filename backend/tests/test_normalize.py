from __future__ import annotations

from domain.models import GuestType, RSVP
from domain.normalize import normalize_csv


def test_sample_csv_normalises_without_errors(sample_csv: str) -> None:
    report = normalize_csv(sample_csv, source_name="sample_guests_400.csv")

    assert report.ok, report.errors
    assert len(report.guests) == 400
    assert report.stats["confirmed"] == 350
    assert report.stats["declined"] == 25
    assert report.stats["accessibility_required"] == 32

    by_id = {guest.guest_id: guest for guest in report.guests}
    assert by_id["G001"].guest_type is GuestType.ELDERLY
    assert by_id["G003"].guardian_id == "G002"
    assert by_id["G003"].rsvp is RSVP.CONFIRMED
    assert by_id["G005"].keep_apart_group == "KA01"
    assert by_id["G006"].keep_apart_group == "KA01"
    assert by_id["G005"].keep_apart_group != by_id["G105"].keep_apart_group


def test_invalid_csv_reports_expected_errors() -> None:
    csv_text = (
        "guest_id,name,family_id,rsvp,guest_type,guardian_id,"
        "accessibility_requirement,friend_group,keep_apart_group,seating_preference\n"
        "G001,Ravi,F01,confirmed,adult,,,,,\n"
        "G001,Priya,F01,confirmed,adult,,,,,\n"
        "G002,Aarav,F01,not-a-rsvp,child,G999,banana,,KA1,teleport\n"
        "G003,Neha,F02,confirmed,child,G999,false,,KA1,\n"
    )
    report = normalize_csv(csv_text)

    assert not report.ok
    codes = {issue.code for issue in report.errors}
    assert "duplicate_guest_id" in codes
    assert "invalid_rsvp" in codes
    assert "invalid_guardian_reference" in codes
    assert "invalid_boolean" in codes
    assert any(issue.code == "unsupported_preference" for issue in report.warnings)
    assert len(report.guests) == 2


def test_missing_columns_are_reported_before_rows() -> None:
    report = normalize_csv("guest_id,name\nG001,Ravi\n")

    assert not report.ok
    assert report.errors[0].code == "missing_columns"
    assert "family_id" in report.errors[0].message
    assert "rsvp" in report.errors[0].message


def test_header_aliases_and_value_aliases_are_supported() -> None:
    csv_text = (
        "Guest ID,Name,Family,RSVP,Type,Guardian,Accessibility,Seating Preference\n"
        "G001,Nani,F01,Yes,Senior,,Yes,warm\n"
        "G002,Aarav,F01,Maybe,Kid,G001,,with_family\n"
    )
    report = normalize_csv(csv_text)

    assert report.ok, report.errors
    assert report.guests[0].guest_type is GuestType.ELDERLY
    assert report.guests[0].rsvp is RSVP.CONFIRMED
    assert report.guests[0].accessibility_required is True
    assert report.guests[1].rsvp is RSVP.PENDING
    assert report.guests[1].guardian_id == "G001"


def test_case_variant_duplicates_and_well_formed_table_tokens_are_handled() -> None:
    csv_text = (
        "guest_id,name,family_id,rsvp,guest_type,seating_preference\n"
        "G001,Ravi,F01,confirmed,adult,table:T01\n"
        "g001,Priya,F01,confirmed,adult,teleport\n"
    )
    report = normalize_csv(csv_text)

    assert not report.ok
    assert any(issue.code == "duplicate_guest_id" for issue in report.errors)
    assert not any(
        issue.code == "unsupported_preference"
        and issue.message.find("table:T01") != -1
        for issue in report.warnings
    )


def test_self_guardian_is_rejected() -> None:
    csv_text = (
        "guest_id,name,family_id,rsvp,guest_type,guardian_id,accessibility_requirement\n"
        "G001,Ravi,F01,confirmed,child,G001,false\n"
    )
    report = normalize_csv(csv_text)

    assert not report.ok
    assert any(issue.code == "self_guardian" for issue in report.errors)
