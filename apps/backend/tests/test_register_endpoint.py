"""
E2E endpoint tests for POST /api/v1/auth/register.

These tests use the SQLite in-memory DB from conftest.py (no real Postgres needed).
"""
import uuid

import pytest


REGISTER_URL = "/api/v1/auth/register"

VALID_PAYLOAD = {
    "email": "sv_test@truong.edu.vn",
    "password": "StrongPass8",
    "full_name": "Nguyễn Văn Test",
    "student_id": "20201999",
}


@pytest.mark.anyio
async def test_register_success_returns_201_with_tokens(client):
    resp = await client.post(REGISTER_URL, json=VALID_PAYLOAD)
    assert resp.status_code == 201

    data = resp.json()
    assert data["access_token"]
    assert data["refresh_token"]
    assert data["token_type"] == "bearer"
    assert data["expires_in"] > 0
    assert data["email"] == VALID_PAYLOAD["email"]
    assert data["full_name"] == VALID_PAYLOAD["full_name"]
    assert uuid.UUID(data["user_id"])


@pytest.mark.anyio
async def test_register_without_student_id(client):
    payload = {
        "email": "no_id@truong.edu.vn",
        "password": "StrongPass8",
        "full_name": "Trần Thị B",
    }
    resp = await client.post(REGISTER_URL, json=payload)
    assert resp.status_code == 201
    data = resp.json()
    assert data["access_token"]
    assert data["email"] == "no_id@truong.edu.vn"


@pytest.mark.anyio
async def test_register_duplicate_email_returns_409(client):
    await client.post(REGISTER_URL, json=VALID_PAYLOAD)

    resp = await client.post(
        REGISTER_URL,
        json={**VALID_PAYLOAD, "student_id": "20209001"},
    )
    assert resp.status_code == 409
    assert "already exists" in resp.json()["message"]


@pytest.mark.anyio
async def test_register_duplicate_student_id_returns_409(client):
    await client.post(REGISTER_URL, json=VALID_PAYLOAD)

    resp = await client.post(
        REGISTER_URL,
        json={**VALID_PAYLOAD, "email": "other@truong.edu.vn"},
    )
    assert resp.status_code == 409
    assert "already exists" in resp.json()["message"]


@pytest.mark.anyio
async def test_register_password_too_short_returns_422(client):
    resp = await client.post(
        REGISTER_URL,
        json={**VALID_PAYLOAD, "password": "short"},
    )
    assert resp.status_code == 422


@pytest.mark.anyio
async def test_register_invalid_email_returns_422(client):
    resp = await client.post(
        REGISTER_URL,
        json={**VALID_PAYLOAD, "email": "not-an-email"},
    )
    assert resp.status_code == 422


@pytest.mark.anyio
async def test_register_missing_full_name_returns_422(client):
    payload = {
        "email": "sv@truong.edu.vn",
        "password": "StrongPass8",
    }
    resp = await client.post(REGISTER_URL, json=payload)
    assert resp.status_code == 422


@pytest.mark.anyio
async def test_registered_user_can_login(client):
    """Sau register, token trả về có thể dùng để list documents (auth works)."""
    reg_resp = await client.post(REGISTER_URL, json=VALID_PAYLOAD)
    assert reg_resp.status_code == 201

    access_token = reg_resp.json()["access_token"]

    # Thử gọi endpoint yêu cầu auth — phải trả 200 (không phải 401)
    docs_resp = await client.get(
        "/api/v1/documents/my",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    # 200 OK hoặc 500 từ service chưa implement, nhưng không phải 401
    assert docs_resp.status_code != 401
