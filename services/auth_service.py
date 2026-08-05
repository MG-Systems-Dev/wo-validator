"""Local email + password auth (bcrypt hashes in public.users).

Sessions live in Streamlit session_state (managed by ui/auth.py).
This module is stateless — no JWT, no external auth provider.
"""

from __future__ import annotations

import uuid

import bcrypt

from db.repository import user_repository


def hash_password(password: str) -> str:
    if not password or not str(password).strip():
        raise RuntimeError("Password is required.")
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    try:
        return bcrypt.checkpw(
            password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except (ValueError, TypeError):
        return False


def sign_in(email: str, password: str) -> dict:
    """Verify email + password against local users table.

    Returns:
        {user_id}
    Raises:
        RuntimeError on invalid credentials or inactive account.
    """
    email = (email or "").strip().lower()
    if not email or not password:
        raise RuntimeError("Invalid email or password.")

    row = user_repository.get_user_by_email_for_auth(email)
    if row is None or not verify_password(password, row.get("password_hash")):
        raise RuntimeError("Invalid email or password.")
    if not row.get("is_active", True):
        raise RuntimeError("Account is deactivated — contact an administrator.")

    return {"user_id": str(row["user_id"])}


def create_user(
    email: str,
    username: str,
    password: str,
    *,
    is_admin: bool = False,
) -> str:
    """Create a user with a bcrypt password hash.

    Returns the new user_id (UUID string).
    Raises RuntimeError on failure (duplicate email/username, empty fields).
    """
    email = (email or "").strip().lower()
    username = (username or "").strip()
    if not email or not username or not password:
        raise RuntimeError("Email, username, and password are required.")

    user_id = str(uuid.uuid4())
    password_hash = hash_password(password)
    try:
        user_repository.create_user(
            user_id,
            email,
            username,
            is_admin,
            password_hash=password_hash,
        )
    except Exception as exc:
        raise RuntimeError(str(exc)) from exc
    return user_id


def sign_out() -> None:
    """No server-side session to revoke; UI clears session_state."""
    return None
