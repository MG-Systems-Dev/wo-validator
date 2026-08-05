"""Unit tests for local bcrypt auth helpers (no DB)."""

from __future__ import annotations

import pytest

from services import auth_service


def test_hash_and_verify_password_roundtrip():
    hashed = auth_service.hash_password("correct horse")
    assert hashed.startswith("$2")
    assert auth_service.verify_password("correct horse", hashed)
    assert not auth_service.verify_password("wrong", hashed)


def test_hash_password_rejects_empty():
    with pytest.raises(RuntimeError, match="required"):
        auth_service.hash_password("")


def test_verify_password_handles_missing_hash():
    assert not auth_service.verify_password("x", None)
    assert not auth_service.verify_password("x", "")
