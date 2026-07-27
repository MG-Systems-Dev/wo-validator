"""Parser for the OneSite Resident Activity report.

Extracts:
  - Move-in records from MOVE-INS sections
  - Renewal identity from RENEWALS SIGNED sections
    (Original Move In Date + Renewal Start Date per unit)

Column positions are isolated in mapping dicts. Each section runs dynamic header
detection; fallback_index values are used when the header row cannot be located.
"""

from __future__ import annotations

import io
import logging
from datetime import date, datetime

import pandas as pd

from services.pandas_dates import parse_one_date_cell

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Column mapping — update ONLY these dicts if the PMS export format changes.
# ---------------------------------------------------------------------------
_RA_COLUMNS: dict[str, dict] = {
    "unit":     {"search": "Bldg/Unit",    "fallback_index": 13},
    "move_in":  {"search": "Move-in Date", "fallback_index": 65},
    "status":   {"search": "Status",       "fallback_index": 6},
}

# RENEWALS SIGNED: OneSite often places unit data one column left of the
# "Bldg/Unit" header label; fallbacks match observed exports.
_RENEWAL_COLUMNS: dict[str, dict] = {
    "unit":     {"search": "Bldg/Unit",              "fallback_index": 3},
    "original": {"search": "Original Move In Date",  "fallback_index": 16},
    "start":    {"search": "Renewal Start Date",     "fallback_index": 59},
}

_SECTION_KEYWORDS: frozenset[str] = frozenset({
    "MOVE-OUTS",
    "MOVE-INS",
    "NOTICES TO VACATE",
    "LEASES EXPIRING",
    "CANCELLED/DENIED",
    "RENEWALS SIGNED",
    "TRANSFERS",
    "PENDING",
})


def _detect_engine(filename: str) -> str:
    return "xlrd" if filename.lower().endswith(".xls") else "openpyxl"


def _cell_text(value) -> str:
    if pd.isna(value):
        return ""
    return str(value).strip()


def _normalize_header_label(value) -> str:
    """Collapse whitespace/newlines so multi-line Excel headers match search keys."""
    return " ".join(_cell_text(value).split())


def _build_col_map(
    df: pd.DataFrame,
    section_row: int,
    columns: dict[str, dict],
    *,
    section_label: str,
) -> dict[str, int]:
    col_map: dict[str, int] = {}
    search_to_field = {v["search"]: k for k, v in columns.items()}

    scan_end = min(section_row + 6, len(df))
    for row_idx in range(section_row + 1, scan_end):
        row = df.iloc[row_idx]
        for col_idx, cell in enumerate(row):
            text = _normalize_header_label(cell)
            if text in search_to_field and search_to_field[text] not in col_map:
                col_map[search_to_field[text]] = col_idx

    for field, cfg in columns.items():
        if field not in col_map:
            logger.warning(
                "resident_activity_parser: header '%s' not found in %s section "
                "at row %d; using fallback index %d",
                cfg["search"], section_label, section_row, cfg["fallback_index"],
            )
            col_map[field] = cfg["fallback_index"]

    return col_map


def _parse_date(value) -> date | None:
    if pd.isna(value):
        return None
    parsed = parse_one_date_cell(value)
    if parsed is not None:
        return parsed
    # RENEWALS Original Move In is sometimes a plain mm/dd/yyyy string.
    if isinstance(value, str) and value.strip():
        for fmt in ("%m/%d/%Y", "%m/%d/%y", "%Y-%m-%d"):
            try:
                return datetime.strptime(value.strip(), fmt).date()
            except ValueError:
                continue
    return None


def _extract_unit_cell(row: pd.Series, unit_col: int) -> str:
    """Read unit code; try unit_col and one column left (RENEWALS header quirk)."""
    candidates = [unit_col]
    if unit_col > 0:
        candidates.append(unit_col - 1)
    for c in candidates:
        if c >= len(row):
            continue
        text = _cell_text(row.iloc[c])
        if text and text != "Bldg/Unit" and "-" in text:
            return text
    return _cell_text(row.iloc[unit_col]) if unit_col < len(row) else ""


def _parse_move_ins_section(df: pd.DataFrame, sec_start: int) -> list[dict]:
    col_map = _build_col_map(df, sec_start, _RA_COLUMNS, section_label="MOVE-INS")
    data_start = sec_start + 4
    records: list[dict] = []

    for row_idx in range(data_start, len(df)):
        row = df.iloc[row_idx]
        col0 = _cell_text(row.iloc[0])

        if col0 in _SECTION_KEYWORDS:
            break
        if "continued from previous page" in col0.lower():
            continue

        unit_val = _cell_text(row.iloc[col_map["unit"]])
        movein_val = row.iloc[col_map["move_in"]]
        status_val = _cell_text(row.iloc[col_map["status"]])

        if not unit_val or unit_val == "Bldg/Unit":
            continue

        move_in_date = _parse_date(movein_val)
        if move_in_date is None:
            continue

        records.append({
            "unit_number": unit_val,
            "move_in_date": move_in_date,
            "resident_status": status_val,
        })

    return records


def _parse_renewals_section(df: pd.DataFrame, sec_start: int) -> list[dict]:
    col_map = _build_col_map(
        df, sec_start, _RENEWAL_COLUMNS, section_label="RENEWALS SIGNED"
    )
    data_start = sec_start + 4
    records: list[dict] = []

    for row_idx in range(data_start, len(df)):
        row = df.iloc[row_idx]
        col0 = _cell_text(row.iloc[0])

        if col0 in _SECTION_KEYWORDS:
            break
        if "continued from previous page" in col0.lower():
            continue

        unit_val = _extract_unit_cell(row, col_map["unit"])
        if not unit_val or unit_val == "Bldg/Unit":
            continue

        original = _parse_date(row.iloc[col_map["original"]])
        start = _parse_date(row.iloc[col_map["start"]])
        if original is None or start is None:
            continue

        records.append({
            "unit_number": unit_val,
            "original_move_in": original,
            "renewal_start_date": start,
        })

    return records


def parse(file_content: bytes, filename: str = "resident_activity.xls") -> dict:
    """Parse a Resident Activity XLS/XLSX file.

    Returns:
        {
            "move_ins": [
                {"unit_number": str, "move_in_date": date, "resident_status": str},
                ...
            ],
            "renewals": [
                {"unit_number": str, "original_move_in": date, "renewal_start_date": date},
                ...
            ],
        }

    MOVE-INS de-duplication / current-resident preference is handled in
    occupancy_service. RENEWALS de-duplication (latest start per unit) is also
    handled there.
    """
    engine = _detect_engine(filename)
    try:
        df = pd.read_excel(io.BytesIO(file_content), header=None, engine=engine)
    except Exception as exc:
        raise ValueError(f"Could not read Resident Activity file: {exc}") from exc

    move_in_sections: list[int] = []
    renewal_sections: list[int] = []
    for i, row in df.iterrows():
        label = _cell_text(row.iloc[0])
        if label == "MOVE-INS":
            move_in_sections.append(i)
        elif label == "RENEWALS SIGNED":
            renewal_sections.append(i)

    move_ins: list[dict] = []
    for sec_start in move_in_sections:
        move_ins.extend(_parse_move_ins_section(df, sec_start))

    renewals: list[dict] = []
    for sec_start in renewal_sections:
        renewals.extend(_parse_renewals_section(df, sec_start))

    if not move_in_sections:
        logger.warning("resident_activity_parser: no MOVE-INS sections found in file")
    if not renewal_sections:
        logger.info("resident_activity_parser: no RENEWALS SIGNED sections found in file")

    logger.info(
        "resident_activity_parser: extracted %d move-in records from %d sections, "
        "%d renewal records from %d sections",
        len(move_ins), len(move_in_sections),
        len(renewals), len(renewal_sections),
    )
    return {"move_ins": move_ins, "renewals": renewals}
