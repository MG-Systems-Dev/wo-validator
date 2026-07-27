"""Repository for unit_occupancy_global — latest known move-in date per unit."""

from __future__ import annotations

from datetime import date, datetime

from psycopg2.extras import RealDictCursor

from db.connection import get_connection


def should_clear_renewal_fields(
    move_in_date: date | None,
    renewal_start_date: date | None,
    original_move_in: date | None,
) -> bool:
    """True when a new move-in should wipe renewer identity (turnover rule).

    Clears only when both renewal fields are present and
    ``move_in_date > renewal_start_date``.
    """
    return (
        move_in_date is not None
        and renewal_start_date is not None
        and original_move_in is not None
        and move_in_date > renewal_start_date
    )


def upsert(property_id: int, unit_id: int, move_in_date: date | None) -> None:
    """Insert or replace move-in date for (property_id, unit_id).

    Applies the turnover clear rule: if both renewal fields are already present
    and ``move_in_date > renewal_start_date``, both renewal fields are set to NULL.
    Otherwise renewal fields are left unchanged.
    """
    conn = get_connection()
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO unit_occupancy_global (property_id, unit_id, move_in_date)
            VALUES (%s, %s, %s)
            ON CONFLICT (property_id, unit_id)
            DO UPDATE SET
                move_in_date = EXCLUDED.move_in_date,
                renewal_start_date = CASE
                    WHEN unit_occupancy_global.renewal_start_date IS NOT NULL
                     AND unit_occupancy_global.original_move_in IS NOT NULL
                     AND EXCLUDED.move_in_date IS NOT NULL
                     AND EXCLUDED.move_in_date > unit_occupancy_global.renewal_start_date
                    THEN NULL
                    ELSE unit_occupancy_global.renewal_start_date
                END,
                original_move_in = CASE
                    WHEN unit_occupancy_global.renewal_start_date IS NOT NULL
                     AND unit_occupancy_global.original_move_in IS NOT NULL
                     AND EXCLUDED.move_in_date IS NOT NULL
                     AND EXCLUDED.move_in_date > unit_occupancy_global.renewal_start_date
                    THEN NULL
                    ELSE unit_occupancy_global.original_move_in
                END,
                updated_at = NOW()
            """,
            (property_id, unit_id, move_in_date),
        )


def upsert_renewal(
    property_id: int,
    unit_id: int,
    renewal_start_date: date,
    original_move_in: date,
) -> None:
    """Always write both renewal identity fields (RENEWALS SIGNED self-heal).

    Does not change ``move_in_date``. Inserts a row if occupancy does not exist yet.
    """
    conn = get_connection()
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO unit_occupancy_global (
                property_id, unit_id, move_in_date,
                renewal_start_date, original_move_in
            )
            VALUES (%s, %s, NULL, %s, %s)
            ON CONFLICT (property_id, unit_id)
            DO UPDATE SET
                renewal_start_date = EXCLUDED.renewal_start_date,
                original_move_in   = EXCLUDED.original_move_in,
                updated_at         = NOW()
            """,
            (property_id, unit_id, renewal_start_date, original_move_in),
        )


def get_all_by_property(property_id: int) -> dict[int, dict]:
    """Return occupancy rows keyed by unit_id.

    Each value:
        ``move_in_date``, ``renewal_start_date``, ``original_move_in`` (each date | None).
    """
    conn = get_connection()
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT unit_id, move_in_date, renewal_start_date, original_move_in
            FROM unit_occupancy_global
            WHERE property_id = %s
            """,
            (property_id,),
        )
        return {
            row["unit_id"]: {
                "move_in_date": row["move_in_date"],
                "renewal_start_date": row["renewal_start_date"],
                "original_move_in": row["original_move_in"],
            }
            for row in cur.fetchall()
        }


def count_by_property(property_id: int) -> int:
    conn = get_connection()
    with conn.cursor() as cur:
        cur.execute(
            "SELECT COUNT(*) FROM unit_occupancy_global WHERE property_id = %s",
            (property_id,),
        )
        return cur.fetchone()[0]


def get_last_updated(property_id: int) -> date | None:
    dt = get_last_updated_at(property_id)
    return dt.date() if dt else None


def get_last_updated_at(property_id: int) -> datetime | None:
    """Latest ``updated_at`` on occupancy rows for this property (includes time)."""
    conn = get_connection()
    with conn.cursor() as cur:
        cur.execute(
            "SELECT MAX(updated_at) FROM unit_occupancy_global WHERE property_id = %s",
            (property_id,),
        )
        result = cur.fetchone()[0]
    if result is None:
        return None
    if isinstance(result, datetime):
        return result
    # Some drivers may return date for a timestamp column
    if isinstance(result, date):
        return datetime.combine(result, datetime.min.time())
    return None


def list_move_in_rows_for_property(property_id: int) -> list[dict]:
    """Occupancy rows joined to unit for Move-In Data tables (property-scoped)."""
    conn = get_connection()
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT
                u.unit_code_raw AS unit,
                o.move_in_date,
                o.updated_at AS record_updated_at
            FROM unit_occupancy_global o
            JOIN unit u
              ON u.property_id = o.property_id AND u.unit_id = o.unit_id
            WHERE o.property_id = %s
            ORDER BY u.unit_code_raw
            """,
            (property_id,),
        )
        return cur.fetchall()
