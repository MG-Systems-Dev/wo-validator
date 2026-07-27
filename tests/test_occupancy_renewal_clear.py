"""Tests for occupancy renewal field-clearing (turnover) rule."""

from __future__ import annotations

from datetime import date

from db.repository.occupancy_repository import should_clear_renewal_fields


def test_clear_when_move_in_after_renewal_start() -> None:
    assert should_clear_renewal_fields(
        date(2026, 3, 12),
        date(2025, 12, 27),
        date(2009, 10, 20),
    )


def test_no_clear_when_move_in_on_or_before_renewal_start() -> None:
    assert not should_clear_renewal_fields(
        date(2025, 12, 27),
        date(2025, 12, 27),
        date(2009, 10, 20),
    )
    assert not should_clear_renewal_fields(
        date(2025, 12, 1),
        date(2025, 12, 27),
        date(2009, 10, 20),
    )


def test_no_clear_when_renewal_identity_incomplete() -> None:
    assert not should_clear_renewal_fields(date(2026, 3, 12), date(2025, 12, 27), None)
    assert not should_clear_renewal_fields(date(2026, 3, 12), None, date(2009, 10, 20))
    assert not should_clear_renewal_fields(None, date(2025, 12, 27), date(2009, 10, 20))
