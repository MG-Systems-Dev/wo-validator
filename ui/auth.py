"""Auth — local email + password (bcrypt) with APP_MODE split.

APP_MODE=admin: no login; auto full-admin session (gate the URL externally).
APP_MODE=user: login required; first-run bootstrap when users table is empty.

Session state written on login / admin bootstrap:
    authenticated            bool
    user_id                  str (UUID)
    user_is_admin            bool
    user_username            str
    user_allowed_properties  list[int]
"""

from __future__ import annotations

import streamlit as st

from config.settings import IS_ADMIN_MODE
from db.repository import user_repository
from services import auth_service

_AUTH_KEYS = (
    "authenticated",
    "user_id",
    "user_is_admin",
    "user_username",
    "user_allowed_properties",
)


def sign_out_current_user() -> None:
    """Sign out the current user and clear all auth session state."""
    auth_service.sign_out()
    for key in _AUTH_KEYS:
        st.session_state.pop(key, None)
    st.session_state["property_id"] = None


def _populate_session(
    user_id: str,
    user_profile: dict,
    allowed_properties: list[int],
) -> None:
    st.session_state.authenticated = True
    st.session_state.user_id = user_id
    st.session_state.user_is_admin = bool(user_profile["is_admin"])
    st.session_state.user_username = user_profile["username"]
    st.session_state.user_allowed_properties = allowed_properties


def _bootstrap_admin_mode() -> None:
    if not st.session_state.get("authenticated"):
        st.session_state.authenticated = True
        st.session_state.user_is_admin = True
        st.session_state.user_username = "admin"
        st.session_state.user_allowed_properties = []
        st.session_state.user_id = "admin"


def _render_first_run_form() -> bool:
    """Render the first-admin setup form. Returns True once admin is created."""
    _, col, _ = st.columns([1, 2, 1])
    with col:
        st.info("No users exist yet. Create the first admin account to get started.")
        with st.form("first_admin_form"):
            st.subheader("Create First Admin")
            email = st.text_input("Email")
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Create Admin Account")

        if submitted:
            email = email.strip()
            username = username.strip()
            if not email or not username or not password:
                st.error("All fields are required.")
                return False
            try:
                user_id = auth_service.create_user(
                    email, username, password, is_admin=True
                )
                profile = user_repository.get_user_by_id(user_id)
                if profile is None:
                    st.error("Setup failed — user profile not found after create.")
                    return False
                _populate_session(user_id, profile, [])
                st.rerun()
            except RuntimeError as exc:
                st.error(f"Setup failed: {exc}")
    return False


def _render_login_form() -> bool:
    """Render the standard login form. Returns False until login succeeds."""
    _, col, _ = st.columns([1, 2, 1])
    with col:
        with st.form("login_form"):
            st.subheader("Work Order App — Login")
            email = st.text_input("Email")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Sign in")

        if submitted:
            email = email.strip()
            try:
                session_data = auth_service.sign_in(email, password)
            except RuntimeError as exc:
                msg = str(exc)
                if "deactivated" in msg.lower():
                    st.error(msg)
                else:
                    st.error("Invalid email or password.")
                return False

            user_id = session_data["user_id"]
            profile = user_repository.get_user_by_id(user_id)
            if profile is None:
                st.error("Account not provisioned — contact an administrator.")
                return False
            if not profile["is_active"]:
                st.error("Account is deactivated — contact an administrator.")
                return False

            allowed = user_repository.get_user_properties(user_id)
            _populate_session(user_id, profile, allowed)
            st.rerun()
    return False


def require_auth() -> bool:
    """Return True if authenticated; otherwise render login (or first-run) form."""
    if IS_ADMIN_MODE:
        _bootstrap_admin_mode()
        return True

    if st.session_state.get("authenticated"):
        return True

    # First-run: no users provisioned yet
    try:
        if user_repository.count_users() == 0:
            return _render_first_run_form()
    except Exception:
        pass  # table may not exist yet — fall through to normal login

    return _render_login_form()
