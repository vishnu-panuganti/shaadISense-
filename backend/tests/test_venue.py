from __future__ import annotations


def test_venue_template_has_forty_well_formed_tables(venue) -> None:
    assert venue.venue_id == "winter_banquet_hall_v1"
    assert len(venue.tables) == 40
    assert len({table.table_id for table in venue.tables}) == 40

    total_capacity = sum(table.capacity for table in venue.tables)
    accessible_capacity = sum(
        table.capacity for table in venue.tables if table.accessible
    )
    near_door_tables = [table for table in venue.tables if table.near_door]

    assert total_capacity == 408
    assert accessible_capacity == 150
    assert len(near_door_tables) == 4
    assert any(table.warmth_score == 10 for table in venue.tables)
    assert all(0 <= table.warmth_score <= 10 for table in venue.tables)
    assert all(table.capacity > 0 for table in venue.tables)
    assert all(table.accessible_route == table.accessible for table in venue.tables)
    assert all(table.emergency_route_access for table in venue.tables)
    assert all(
        not table.accessible or table.feasible_for_accessible_guests
        for table in venue.tables
    )
