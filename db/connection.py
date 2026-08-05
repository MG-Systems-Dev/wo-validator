"""Database connection — thread-safe, Streamlit-compatible.

Uses threading.local() so each Streamlit worker thread gets its own
psycopg2 connection.  @st.cache_resource caches only the DATABASE_URL
string so it is read from secrets exactly once per worker process.

Notes:
  - Railway Postgres: use the service ``DATABASE_URL`` (internal or public).
  - sslmode=require is appended automatically when missing from a URI.
  - prepare_threshold=None disables server-side prepared statements when
    connecting through PgBouncer transaction mode.
"""

from __future__ import annotations

import contextlib
import threading

import psycopg2
import streamlit as st

from config.settings import resolve_database_url


_local = threading.local()


@st.cache_resource
def _get_database_url() -> str:
    return resolve_database_url()


def _connect(url: str):
    """psycopg2 connect; prepare_threshold is psycopg3-only on some builds."""
    try:
        return psycopg2.connect(url, prepare_threshold=None)
    except TypeError:
        conn = psycopg2.connect(url)
        if hasattr(conn, "prepare_threshold"):
            conn.prepare_threshold = None
        return conn


def get_connection():
    """Return the thread-local psycopg2 connection, reconnecting if closed."""
    conn = getattr(_local, "conn", None)
    if conn is None or conn.closed:
        url = _get_database_url()
        try:
            _local.conn = _connect(url)
        except psycopg2.OperationalError as exc:
            msg = str(exc).lower()
            if "password authentication failed" in msg:
                raise RuntimeError(
                    "Database password was rejected. Confirm ``DATABASE_URL`` or "
                    "``DATABASE_HOST`` + ``DATABASE_PASSWORD`` in Railway Variables / "
                    "``.streamlit/secrets.toml`` (plain password in split keys; "
                    "see ``secrets.toml.example``)."
                ) from exc
            if "connection refused" in msg or "could not connect" in msg:
                raise RuntimeError(
                    "Could not reach the database server. Check host/port, that the "
                    "Postgres service is running, and that you are using the correct "
                    "Railway public or private ``DATABASE_URL``. Unset a stale shell "
                    "``export DATABASE_URL=…`` if it points at an old host. "
                    "Restart Streamlit and **Clear cache**."
                ) from exc
            if "tenant" in msg and "not found" in msg:
                raise RuntimeError(
                    "Database pooler rejected the user/tenant. Verify host, user, and "
                    "project credentials match your current Postgres provider. "
                    f"Details: {exc}"
                ) from exc
            raise RuntimeError(
                "Database connection failed. Set ``DATABASE_URL`` (or split "
                "``DATABASE_*`` keys) in Railway Variables / secrets with "
                f"``sslmode=require``. Details: {exc}"
            ) from exc
        except Exception as exc:
            raise RuntimeError(
                "Database connection failed (non-operational error). Check secrets and "
                f"psycopg2 compatibility. Details: {exc}"
            ) from exc
        _local.conn.autocommit = True
    return _local.conn


@contextlib.contextmanager
def transaction():
    """Wrap a block of DB writes in a single all-or-nothing transaction."""
    conn = get_connection()
    conn.autocommit = False
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.autocommit = True
