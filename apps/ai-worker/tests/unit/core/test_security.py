from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from jose import jwt

from src.core.config import get_settings
from src.core.security import InvalidTokenError, verify_jwt_token

_SECRET = "security-test-secret-1234567890abcd"


def _token(**claims: object) -> str:
    payload = {
        "sub": "user-1",
        "role": "student",
        "type": "access",
        "iss": "backend",
        "aud": "ai-worker",
        "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
    } | claims
    return jwt.encode(payload, _SECRET, algorithm="HS256")


@pytest.fixture(autouse=True)
def _settings(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", _SECRET)
    monkeypatch.setenv("JWT_ISSUER", "backend")
    monkeypatch.setenv("JWT_AUDIENCE", "ai-worker")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_verify_jwt_token_accepts_expected_issuer_audience_and_role() -> None:
    payload = verify_jwt_token(_token(), allowed_roles={"student"})

    assert payload["sub"] == "user-1"


def test_verify_jwt_token_rejects_wrong_audience() -> None:
    with pytest.raises(InvalidTokenError):
        verify_jwt_token(_token(aud="other-service"))


def test_verify_jwt_token_rejects_disallowed_role() -> None:
    with pytest.raises(InvalidTokenError, match="role"):
        verify_jwt_token(_token(role="student"), allowed_roles={"admin"})


def test_verify_jwt_token_rejects_refresh_token_type() -> None:
    with pytest.raises(InvalidTokenError, match="type"):
        verify_jwt_token(_token(type="refresh"))
