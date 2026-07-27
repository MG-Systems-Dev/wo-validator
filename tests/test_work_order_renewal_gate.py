"""Classifier Gate B — renewer veto of move-in-window Make Ready."""

from __future__ import annotations

import io
from datetime import date
from unittest.mock import patch

import openpyxl
import pytest

from services import work_order_validator_service as wovs


def _sr_bytes(rows: list[dict]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    headers = [
        "Number",
        "Location",
        "Created date",
        "Due date",
        "Days open",
        "Service Category",
        "Issue",
        "Assigned to",
        "Priority",
        "Status",
    ]
    ws.append(headers)
    for r in rows:
        ws.append([r.get(h) for h in headers])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _run_validate(occupancy: dict, unit_rows: list[dict], sr_rows: list[dict]) -> list[dict]:
    with (
        patch.object(wovs.occupancy_service, "get_all_occupancy", return_value=occupancy),
        patch.object(wovs.unit_repository, "get_by_property", return_value=unit_rows),
    ):
        return wovs.validate(1, _sr_bytes(sr_rows))


def test_renewer_never_make_ready_via_move_in_window() -> None:
    unit_rows = [{"unit_code_norm": "4-07-5774", "unit_id": 101}]
    occupancy = {
        101: {
            "move_in_date": date(2026, 3, 12),
            "renewal_start_date": date(2025, 12, 27),
            "original_move_in": date(2009, 10, 20),
        }
    }
    rows = _run_validate(
        occupancy,
        unit_rows,
        [
            {
                "Number": "1",
                "Location": "4-07-5774",
                "Created date": date(2026, 3, 13),
                "Service Category": "Plumbing",
                "Issue": "Leak",
                "Assigned to": "Unassigned",
            }
        ],
    )
    assert rows[0]["wo_classification"] == "Service Technician"
    assert rows[0]["days_since_move_in"] == 1


def test_non_renewer_still_make_ready_via_move_in_window() -> None:
    unit_rows = [{"unit_code_norm": "9-01-0101", "unit_id": 202}]
    occupancy = {
        202: {
            "move_in_date": date(2026, 3, 12),
            "renewal_start_date": None,
            "original_move_in": None,
        }
    }
    rows = _run_validate(
        occupancy,
        unit_rows,
        [
            {
                "Number": "1",
                "Location": "9-01-0101",
                "Created date": date(2026, 3, 13),
                "Service Category": "Plumbing",
                "Issue": "Leak",
                "Assigned to": "Unassigned",
            }
        ],
    )
    assert rows[0]["wo_classification"] == "Make Ready"


def test_renewer_service_text_still_make_ready() -> None:
    unit_rows = [{"unit_code_norm": "4-07-5774", "unit_id": 101}]
    occupancy = {
        101: {
            "move_in_date": date(2026, 3, 12),
            "renewal_start_date": date(2025, 12, 27),
            "original_move_in": date(2009, 10, 20),
        }
    }
    rows = _run_validate(
        occupancy,
        unit_rows,
        [
            {
                "Number": "1",
                "Location": "4-07-5774",
                "Created date": date(2026, 3, 13),
                "Service Category": "Make Ready",
                "Issue": "Inspection and make ready",
                "Assigned to": "Unassigned",
            }
        ],
    )
    assert rows[0]["wo_classification"] == "Make Ready"


def test_renewer_assignee_allowlist_still_make_ready() -> None:
    unit_rows = [{"unit_code_norm": "4-07-5774", "unit_id": 101}]
    occupancy = {
        101: {
            "move_in_date": date(2026, 3, 12),
            "renewal_start_date": date(2025, 12, 27),
            "original_move_in": date(2009, 10, 20),
        }
    }
    rows = _run_validate(
        occupancy,
        unit_rows,
        [
            {
                "Number": "1",
                "Location": "4-07-5774",
                "Created date": date(2026, 3, 13),
                "Service Category": "Plumbing",
                "Issue": "Leak",
                "Assigned to": "Miguel Gonzalez",
            }
        ],
    )
    assert rows[0]["wo_classification"] == "Make Ready"


@pytest.mark.parametrize(
    "unit,move_in,created,orig,renewal_start",
    [
        ("4-07-5774", date(2026, 3, 12), date(2026, 3, 13), date(2009, 10, 20), date(2025, 12, 27)),
        # Synthetic Created inside strict window — direct veto assertion (not discovery dates).
        ("3-26-0203", date(2026, 3, 4), date(2026, 3, 10), date(2023, 5, 2), date(2025, 9, 12)),
        ("3-32-0207", date(2026, 3, 28), date(2026, 4, 2), date(2024, 4, 30), date(2025, 7, 30)),
    ],
)
def test_discovery_regression_units_not_make_ready_via_window(
    unit: str,
    move_in: date,
    created: date,
    orig: date,
    renewal_start: date,
) -> None:
    """Seeded discovery units: with renewal identity, move-in window must not fire."""
    unit_rows = [{"unit_code_norm": unit, "unit_id": 1}]
    occupancy = {
        1: {
            "move_in_date": move_in,
            "renewal_start_date": renewal_start,
            "original_move_in": orig,
        }
    }
    rows = _run_validate(
        occupancy,
        unit_rows,
        [
            {
                "Number": "1",
                "Location": unit,
                "Created date": created,
                "Service Category": "General",
                "Issue": "Repair",
                "Assigned to": "Unassigned",
            }
        ],
    )
    assert rows[0]["wo_classification"] != "Make Ready"
    assert rows[0]["wo_classification"] == "Service Technician"


def test_discovery_regression_3_26_0203_real_plus28_day_values() -> None:
    """Real discovery values for 3-26-0203: Created is +28 days after stale move_in_date."""
    unit = "3-26-0203"
    unit_rows = [{"unit_code_norm": unit, "unit_id": 1}]
    occupancy = {
        1: {
            "move_in_date": date(2026, 3, 4),
            "renewal_start_date": date(2025, 9, 12),
            "original_move_in": date(2023, 5, 2),
        }
    }
    rows = _run_validate(
        occupancy,
        unit_rows,
        [
            {
                "Number": "1",
                "Location": unit,
                "Created date": date(2026, 4, 1),
                "Service Category": "General",
                "Issue": "Repair",
                "Assigned to": "Unassigned",
            }
        ],
    )
    assert rows[0]["days_since_move_in"] == 28
    assert rows[0]["wo_classification"] != "Make Ready"
    assert rows[0]["wo_classification"] == "Service Technician"


def test_is_renewer_requires_both_fields() -> None:
    assert not wovs._is_renewer(None)
    assert not wovs._is_renewer({"renewal_start_date": date(2025, 1, 1), "original_move_in": None})
    assert not wovs._is_renewer({"renewal_start_date": None, "original_move_in": date(2020, 1, 1)})
    assert wovs._is_renewer(
        {"renewal_start_date": date(2025, 1, 1), "original_move_in": date(2020, 1, 1)}
    )
