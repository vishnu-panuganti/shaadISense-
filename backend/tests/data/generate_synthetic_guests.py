"""Generate deterministic synthetic CSV fixtures for ShaadiSense tests/demo.

Run from anywhere with:
    python backend/tests/data/generate_synthetic_guests.py

All guest names are explicitly labelled synthetic. No real customer data is used.
"""

from __future__ import annotations

import csv
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
HEADER = [
    "guest_id",
    "name",
    "family_id",
    "rsvp",
    "guest_type",
    "guardian_id",
    "accessibility_requirement",
    "friend_group",
    "keep_apart_group",
    "seating_preference",
]

SPECIAL_NAMES = {
    "G001": "Synthetic Nani",
    "G002": "Synthetic Priya",
    "G003": "Synthetic Aarav",
    "G004": "Synthetic Meera",
    "G005": "Synthetic Rakesh",
    "G006": "Synthetic Mohan",
}

KEEP_APART = {
    "G005": "KA01",
    "G006": "KA01",
    "G105": "KA02",
    "G106": "KA02",
    "G205": "KA03",
    "G207": "KA03",
    "G305": "KA04",
    "G308": "KA04",
}


def build_rows() -> list[dict[str, str]]:
    rng = random.Random(20261217)
    accessibility_ids = {
        f"G{number:03d}" for number in rng.sample(range(1, 401), 32)
    }

    rows: list[dict[str, str]] = []
    for family_index in range(1, 21):
        family_id = f"F{family_index:02d}"
        base = (family_index - 1) * 20
        for position in range(1, 21):
            number = base + position
            guest_id = f"G{number:03d}"

            if number <= 350:
                rsvp = "confirmed"
            elif number <= 375:
                rsvp = "pending"
            else:
                rsvp = "declined"

            if number == 1:
                guest_type = "elderly"
            elif number == 2:
                guest_type = "adult"
            elif position in (3, 4):
                guest_type = "child"
            elif position % 13 == 0:
                guest_type = "elderly"
            elif position % 9 == 0:
                guest_type = "child"
            else:
                guest_type = "adult"

            guardian_id = (
                f"G{base + 2:03d}"
                if guest_type == "child" and position not in (1, 2)
                else ""
            )

            if guest_id in accessibility_ids:
                accessibility = "true"
                preference = "accessible"
            elif guest_type == "elderly":
                accessibility = "false"
                preference = "warm"
            elif number % 7 == 0:
                accessibility = "false"
                preference = "away_from_door"
            elif number % 3 == 0:
                accessibility = "false"
                preference = "with_family"
            else:
                accessibility = "false"
                preference = ""

            rows.append(
                {
                    "guest_id": guest_id,
                    "name": SPECIAL_NAMES.get(guest_id, f"Synthetic Guest {guest_id}"),
                    "family_id": family_id,
                    "rsvp": rsvp,
                    "guest_type": guest_type,
                    "guardian_id": guardian_id,
                    "accessibility_requirement": accessibility,
                    "friend_group": f"FR{(number % 10) + 1:02d}",
                    "keep_apart_group": KEEP_APART.get(guest_id, ""),
                    "seating_preference": preference,
                }
            )
    return rows


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=HEADER)
        writer.writeheader()
        writer.writerows(rows)


def build_infeasible_accessibility_rows() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for number in range(1, 161):
        guest_id = f"W{number:03d}"
        rows.append(
            {
                "guest_id": guest_id,
                "name": f"Synthetic Wheelchair Guest {guest_id}",
                "family_id": f"WF{((number - 1) // 10) + 1:02d}",
                "rsvp": "confirmed",
                "guest_type": "adult",
                "guardian_id": "",
                "accessibility_requirement": "true",
                "friend_group": "",
                "keep_apart_group": "",
                "seating_preference": "accessible",
            }
        )
    return rows


def build_over_capacity_rows() -> list[dict[str, str]]:
    rows = build_rows()
    for number in range(351, 451):
        guest_id = f"X{number:03d}"
        rows.append(
            {
                "guest_id": guest_id,
                "name": f"Synthetic Extra Guest {guest_id}",
                "family_id": f"XF{((number - 351) // 10) + 1:02d}",
                "rsvp": "confirmed",
                "guest_type": "adult",
                "guardian_id": "",
                "accessibility_requirement": "false",
                "friend_group": "",
                "keep_apart_group": "",
                "seating_preference": "",
            }
        )
    return rows


def main() -> None:
    HERE.mkdir(parents=True, exist_ok=True)
    root_data = HERE.parents[2] / "data"
    root_data.mkdir(parents=True, exist_ok=True)

    sample_rows = build_rows()
    write_csv(HERE / "sample_guests_400.csv", sample_rows)
    write_csv(root_data / "sample_guests_400.csv", sample_rows)
    write_csv(HERE / "infeasible_accessibility.csv", build_infeasible_accessibility_rows())
    write_csv(HERE / "infeasible_capacity.csv", build_over_capacity_rows())

    invalid_rows = [
        {
            "guest_id": "G001",
            "name": "Synthetic Duplicate",
            "family_id": "F01",
            "rsvp": "confirmed",
            "guest_type": "adult",
            "guardian_id": "",
            "accessibility_requirement": "false",
            "friend_group": "",
            "keep_apart_group": "",
            "seating_preference": "",
        },
        {
            "guest_id": "G001",
            "name": "Synthetic Duplicate Two",
            "family_id": "F01",
            "rsvp": "confirmed",
            "guest_type": "adult",
            "guardian_id": "",
            "accessibility_requirement": "false",
            "friend_group": "",
            "keep_apart_group": "",
            "seating_preference": "",
        },
        {
            "guest_id": "G002",
            "name": "Synthetic Bad Guardian",
            "family_id": "F01",
            "rsvp": "maybe-not-valid",
            "guest_type": "child",
            "guardian_id": "G999",
            "accessibility_requirement": "banana",
            "friend_group": "",
            "keep_apart_group": "",
            "seating_preference": "teleport",
        },
        {
            "guest_id": "G003",
            "name": "Synthetic Missing Guardian",
            "family_id": "F02",
            "rsvp": "confirmed",
            "guest_type": "child",
            "guardian_id": "G999",
            "accessibility_requirement": "false",
            "friend_group": "",
            "keep_apart_group": "",
            "seating_preference": "",
        },
    ]
    write_csv(HERE / "invalid_guests.csv", invalid_rows)
    print("Wrote synthetic CSV fixtures to", HERE)


if __name__ == "__main__":
    main()
