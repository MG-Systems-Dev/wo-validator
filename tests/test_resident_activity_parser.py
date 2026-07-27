"""Tests for Resident Activity MOVE-INS + RENEWALS SIGNED parsing."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import openpyxl
import pytest

from services.parsers import resident_activity_parser

RAW = Path(__file__).resolve().parents[1] / "Raww data"


def _write_minimal_ra(path: Path) -> None:
    """Build a tiny workbook with one MOVE-INS and one RENEWALS SIGNED section."""
    wb = openpyxl.Workbook()
    ws = wb.active

    # MOVE-INS section at row 1 (1-based) → index 0
    ws.append(["MOVE-INS"])
    ws.append(["", "", "", "", "", "", "Status", "", "", "", "", "", "", "Bldg/Unit"])
    # pad to col 65 for Move-in Date header
    headers = [""] * 66
    headers[6] = "Status"
    headers[13] = "Bldg/Unit"
    headers[65] = "Move-in Date"
    ws.append(headers)
    ws.append([])  # spacer so data starts at section+4
    data = [""] * 66
    data[0] = ""
    data[6] = "Current resident"
    data[13] = "3-01-9999"
    data[65] = date(2026, 1, 15)
    ws.append(data)

    # RENEWALS SIGNED
    ws.append(["RENEWALS SIGNED"])
    ren_headers = [""] * 60
    ren_headers[4] = "Bldg/Unit"
    ren_headers[16] = "Original Move In Date"
    ren_headers[59] = "Renewal Start Date"
    ws.append(ren_headers)
    ws.append([])
    ws.append(["Name", "", "", "", "Bldg/Unit"])  # row section+4-ish labels
    # data row: unit at col 3 (0-based index 3), dates at 16 and 59
    ren_data = [""] * 60
    ren_data[0] = "Doe, Jane"
    ren_data[3] = "5-11-0204"
    ren_data[16] = date(2023, 5, 16)
    ren_data[59] = date(2025, 8, 16)
    ws.append(ren_data)

    wb.save(path)


def test_parse_move_ins_and_renewals_synthetic(tmp_path: Path) -> None:
    path = tmp_path / "ra.xlsx"
    _write_minimal_ra(path)
    parsed = resident_activity_parser.parse(path.read_bytes(), path.name)

    assert len(parsed["move_ins"]) == 1
    mi = parsed["move_ins"][0]
    assert mi["unit_number"] == "3-01-9999"
    assert mi["move_in_date"] == date(2026, 1, 15)
    assert mi["resident_status"] == "Current resident"

    assert len(parsed["renewals"]) == 1
    rn = parsed["renewals"][0]
    assert rn["unit_number"] == "5-11-0204"
    assert rn["original_move_in"] == date(2023, 5, 16)
    assert rn["renewal_start_date"] == date(2025, 8, 16)


@pytest.mark.skipif(
    not (RAW / "Resident+Activity_7c230-310.xls").exists(),
    reason="full Resident Activity sample not present",
)
def test_parse_real_ra_move_ins_unaffected_and_renewals_present() -> None:
    path = RAW / "Resident+Activity_7c230-310.xls"
    parsed = resident_activity_parser.parse(path.read_bytes(), path.name)

    assert len(parsed["move_ins"]) >= 1000
    assert all("move_in_date" in r and "unit_number" in r for r in parsed["move_ins"])
    assert len(parsed["renewals"]) >= 1000

    by_unit = {r["unit_number"]: r for r in parsed["renewals"]}
    assert by_unit["4-07-5774"]["original_move_in"] == date(2009, 10, 20)
    assert by_unit["4-07-5774"]["renewal_start_date"] == date(2025, 12, 27)


@pytest.mark.skipif(
    not (RAW / "Resident+Activity_230-310.xls").exists(),
    reason="renewals-only sample not present",
)
def test_parse_renewals_only_file_has_zero_move_ins() -> None:
    path = RAW / "Resident+Activity_230-310.xls"
    parsed = resident_activity_parser.parse(path.read_bytes(), path.name)
    assert parsed["move_ins"] == []
    assert len(parsed["renewals"]) > 0
