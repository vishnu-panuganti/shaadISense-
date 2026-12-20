"""CSV validation and normalisation for guest uploads."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, replace
from typing import Iterable, Mapping

from .constraints import SUPPORTED_PREFERENCES, parse_preference_tokens
from .models import Guest, GuestType, RSVP

REQUIRED_COLUMNS = ("guest_id", "name", "family_id", "rsvp", "guest_type")
OPTIONAL_COLUMNS = (
    "guardian_id",
    "accessibility_requirement",
    "friend_group",
    "keep_apart_group",
    "seating_preference",
)
ALL_COLUMNS = REQUIRED_COLUMNS + OPTIONAL_COLUMNS

HEADER_ALIASES = {
    "guest": "guest_id",
    "guest id": "guest_id",
    "id": "guest_id",
    "family": "family_id",
    "family id": "family_id",
    "rsvp status": "rsvp",
    "type": "guest_type",
    "guest type": "guest_type",
    "guardian": "guardian_id",
    "guardian id": "guardian_id",
    "accessibility": "accessibility_requirement",
    "wheelchair": "accessibility_requirement",
    "accessibility required": "accessibility_requirement",
    "wheelchair_required": "accessibility_requirement",
    "accessibility requirement": "accessibility_requirement",
    "friend": "friend_group",
    "friend group": "friend_group",
    "keep apart": "keep_apart_group",
    "keep apart group": "keep_apart_group",
    "preference": "seating_preference",
    "seating preference": "seating_preference",
}

TRUE_VALUES = {"true", "yes", "y", "1"}
FALSE_VALUES = {"false", "no", "n", "0", ""}

RSVP_ALIASES = {
    "confirmed": RSVP.CONFIRMED,
    "confirm": RSVP.CONFIRMED,
    "yes": RSVP.CONFIRMED,
    "y": RSVP.CONFIRMED,
    "attending": RSVP.CONFIRMED,
    "declined": RSVP.DECLINED,
    "decline": RSVP.DECLINED,
    "no": RSVP.DECLINED,
    "n": RSVP.DECLINED,
    "not_attending": RSVP.DECLINED,
    "pending": RSVP.PENDING,
    "maybe": RSVP.PENDING,
    "tbc": RSVP.PENDING,
    "awaiting": RSVP.PENDING,
}

GUEST_TYPE_ALIASES = {
    "elderly": GuestType.ELDERLY,
    "elder": GuestType.ELDERLY,
    "senior": GuestType.ELDERLY,
    "adult": GuestType.ADULT,
    "adults": GuestType.ADULT,
    "child": GuestType.CHILD,
    "kid": GuestType.CHILD,
    "children": GuestType.CHILD,
}


@dataclass(frozen=True)
class ValidationIssue:
    row: int | None
    column: str | None
    code: str
    message: str
    severity: str = "error"


@dataclass(frozen=True)
class NormalizationReport:
    guests: tuple[Guest, ...]
    issues: tuple[ValidationIssue, ...]
    stats: Mapping[str, object]

    @property
    def ok(self) -> bool:
        return not any(issue.severity == "error" for issue in self.issues)

    @property
    def errors(self) -> tuple[ValidationIssue, ...]:
        return tuple(issue for issue in self.issues if issue.severity == "error")

    @property
    def warnings(self) -> tuple[ValidationIssue, ...]:
        return tuple(issue for issue in self.issues if issue.severity == "warning")


def _normalise_header(value: str | None) -> str:
    if not value:
        return ""
    header = value.strip().lower().lstrip("\ufeff")
    header = header.replace("-", "_").replace(" ", "_")
    while "__" in header:
        header = header.replace("__", "_")
    alias_key = header.replace("_", " ")
    return HEADER_ALIASES.get(alias_key, header)


def _issue(
    issues: list[ValidationIssue],
    *,
    row: int | None,
    column: str | None,
    code: str,
    message: str,
    severity: str = "error",
) -> None:
    issues.append(
        ValidationIssue(
            row=row,
            column=column,
            code=code,
            message=message,
            severity=severity,
        )
    )


def _parse_rsvp(
    value: str, *, row: int, issues: list[ValidationIssue]
) -> RSVP | None:
    token = value.strip().lower().replace("-", "_")
    if not token:
        _issue(issues, row=row, column="rsvp", code="missing_value", message="RSVP is required.")
        return None
    rsvp = RSVP_ALIASES.get(token)
    if rsvp is None:
        _issue(
            issues,
            row=row,
            column="rsvp",
            code="invalid_rsvp",
            message=f"Invalid RSVP '{value}'. Expected confirmed, declined, or pending.",
        )
    return rsvp


def _parse_guest_type(
    value: str, *, row: int, issues: list[ValidationIssue]
) -> GuestType | None:
    token = value.strip().lower().replace("-", "_")
    if not token:
        _issue(
            issues,
            row=row,
            column="guest_type",
            code="missing_value",
            message="Guest type is required.",
        )
        return None
    guest_type = GUEST_TYPE_ALIASES.get(token)
    if guest_type is None:
        _issue(
            issues,
            row=row,
            column="guest_type",
            code="invalid_guest_type",
            message=f"Invalid guest type '{value}'. Expected elderly, adult, or child.",
        )
    return guest_type


def _parse_bool(
    value: str, *, row: int, column: str, issues: list[ValidationIssue]
) -> bool | None:
    token = value.strip().lower()
    if token in TRUE_VALUES:
        return True
    if token in FALSE_VALUES:
        return False
    _issue(
        issues,
        row=row,
        column=column,
        code="invalid_boolean",
        message=f"Invalid boolean '{value}' in {column}. Expected true/false, yes/no, or 1/0.",
    )
    return None


def _clean_row(row: Mapping[str, str | None]) -> dict[str, str]:
    return {
        str(key): (str(value).strip() if value is not None else "")
        for key, value in row.items()
        if key is not None
    }


def normalize_csv(csv_text: str, *, source_name: str = "upload.csv") -> NormalizationReport:
    """Parse CSV text, validate it, and return normalised guests plus issues."""

    issues: list[ValidationIssue] = []
    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
    if not reader.fieldnames:
        _issue(
            issues,
            row=None,
            column=None,
            code="empty_csv",
            message=f"{source_name} is empty or has no header row.",
        )
        return NormalizationReport(guests=(), issues=tuple(issues), stats={})

    headers = [_normalise_header(header) for header in reader.fieldnames]
    duplicate_headers = {header for header in headers if headers.count(header) > 1 and header}
    if duplicate_headers:
        _issue(
            issues,
            row=1,
            column=None,
            code="duplicate_columns",
            message=f"Duplicate CSV columns: {', '.join(sorted(duplicate_headers))}.",
        )
        return NormalizationReport(guests=(), issues=tuple(issues), stats={})

    missing = [column for column in REQUIRED_COLUMNS if column not in headers]
    if missing:
        _issue(
            issues,
            row=1,
            column=None,
            code="missing_columns",
            message=f"Missing required columns: {', '.join(missing)}.",
        )
        return NormalizationReport(guests=(), issues=tuple(issues), stats={})

    reader.fieldnames = headers
    rows = list(reader)
    return normalize_rows(rows, source_name=source_name, issues=issues)


def normalize_rows(
    rows: Iterable[Mapping[str, str | None]],
    *,
    source_name: str = "upload.csv",
    issues: list[ValidationIssue] | None = None,
) -> NormalizationReport:
    """Validate already-parsed rows. Kept separate for handler reuse/testing."""

    all_issues: list[ValidationIssue] = list(issues or [])
    guests: list[Guest] = []
    row_numbers: dict[str, int] = {}
    rows_seen = 0

    for index, raw_row in enumerate(rows, start=2):
        rows_seen += 1
        row = _clean_row(raw_row)
        guest_id = row.get("guest_id", "")

        if None in raw_row and raw_row[None]:
            _issue(
                all_issues,
                row=index,
                column=None,
                code="extra_columns",
                message="Row has more values than the header row; extra values were ignored.",
                severity="warning",
            )

        if not guest_id:
            _issue(
                all_issues,
                row=index,
                column="guest_id",
                code="missing_value",
                message="guest_id is required.",
            )
            continue
        duplicate_key = next(
            (key for key in row_numbers if key.casefold() == guest_id.casefold()), None
        )
        if duplicate_key is not None:
            _issue(
                all_issues,
                row=index,
                column="guest_id",
                code="duplicate_guest_id",
                message=(
                    f"Duplicate guest_id '{guest_id}' "
                    f"(first seen on row {row_numbers[duplicate_key]})."
                ),
            )
            continue
        row_numbers[guest_id] = index

        name = row.get("name", "")
        family_id = row.get("family_id", "")
        if not name:
            _issue(
                all_issues,
                row=index,
                column="name",
                code="missing_value",
                message=f"name is required for guest '{guest_id}'.",
            )
        if not family_id:
            _issue(
                all_issues,
                row=index,
                column="family_id",
                code="missing_value",
                message=f"family_id is required for guest '{guest_id}'.",
            )

        rsvp = _parse_rsvp(row.get("rsvp", ""), row=index, issues=all_issues)
        guest_type = _parse_guest_type(row.get("guest_type", ""), row=index, issues=all_issues)
        accessibility_required = _parse_bool(
            row.get("accessibility_requirement", ""),
            row=index,
            column="accessibility_requirement",
            issues=all_issues,
        )

        preference = row.get("seating_preference", "") or None
        if preference:
            for token in parse_preference_tokens(preference):
                is_table_token = bool(re.fullmatch(r"table:[A-Za-z0-9_-]+", token))
                if token not in SUPPORTED_PREFERENCES and not is_table_token:
                    _issue(
                        all_issues,
                        row=index,
                        column="seating_preference",
                        code="unsupported_preference",
                        message=f"Unsupported seating preference '{token}' for guest '{guest_id}'.",
                        severity="warning",
                    )

        if not name or not family_id or rsvp is None or guest_type is None or accessibility_required is None:
            continue

        guests.append(
            Guest(
                guest_id=guest_id,
                name=name,
                family_id=family_id,
                rsvp=rsvp,
                guest_type=guest_type,
                guardian_id=row.get("guardian_id", "") or None,
                accessibility_required=accessibility_required,
                friend_group=row.get("friend_group", "") or None,
                keep_apart_group=row.get("keep_apart_group", "") or None,
                seating_preference=preference,
            )
        )

    guest_map = {guest.guest_id: guest for guest in guests}
    for guest in guests:
        if not guest.guardian_id:
            if guest.guest_type is GuestType.CHILD:
                _issue(
                    all_issues,
                    row=row_numbers.get(guest.guest_id),
                    column="guardian_id",
                    code="child_without_guardian",
                    message=(
                        f"Child '{guest.guest_id}' has no guardian; no guardian constraint will apply."
                    ),
                    severity="warning",
                )
            continue
        if guest.guardian_id == guest.guest_id:
            _issue(
                all_issues,
                row=row_numbers.get(guest.guest_id),
                column="guardian_id",
                code="self_guardian",
                message=f"Guest '{guest.guest_id}' cannot be their own guardian.",
            )
            guests[guests.index(guest)] = replace(guest, guardian_id=None)
            continue
        guardian = guest_map.get(guest.guardian_id)
        if guardian is None:
            _issue(
                all_issues,
                row=row_numbers.get(guest.guest_id),
                column="guardian_id",
                code="invalid_guardian_reference",
                message=(
                    f"Guest '{guest.guest_id}' references unknown guardian "
                    f"'{guest.guardian_id}'."
                ),
            )
            continue
        if guest.guest_type is GuestType.CHILD and guardian.guest_type is GuestType.CHILD:
            _issue(
                all_issues,
                row=row_numbers.get(guest.guest_id),
                column="guardian_id",
                code="invalid_guardian_type",
                message=f"Guardian '{guardian.guest_id}' is also a child.",
                severity="warning",
            )

    stats = {
        "rows_seen": rows_seen,
        "guests_normalized": len(guests),
        "confirmed": sum(guest.rsvp is RSVP.CONFIRMED for guest in guests),
        "declined": sum(guest.rsvp is RSVP.DECLINED for guest in guests),
        "pending": sum(guest.rsvp is RSVP.PENDING for guest in guests),
        "accessibility_required": sum(guest.accessibility_required for guest in guests),
        "children_with_guardian": sum(guest.is_child_with_guardian for guest in guests),
        "errors": sum(issue.severity == "error" for issue in all_issues),
        "warnings": sum(issue.severity == "warning" for issue in all_issues),
        "source": source_name,
    }

    return NormalizationReport(
        guests=tuple(guests),
        issues=tuple(all_issues),
        stats={key: int(value) if isinstance(value, bool) else value for key, value in stats.items()},
    )
