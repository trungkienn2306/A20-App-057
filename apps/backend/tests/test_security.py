import pytest
from jose import JWTError

from app.core.security import (
    ACCESS_TOKEN_TYPE,
    REFRESH_TOKEN_TYPE,
    create_access_token,
    create_refresh_token,
    decode_access_token,
    decode_refresh_token,
    hash_password,
    verify_password,
)


class TestPasswordHashing:
    def test_hash_returns_string(self):
        assert isinstance(hash_password("secret"), str)

    def test_hash_differs_from_plaintext(self):
        assert hash_password("secret") != "secret"

    def test_verify_correct_password(self):
        hashed = hash_password("mysecret")
        assert verify_password("mysecret", hashed) is True

    def test_verify_wrong_password(self):
        hashed = hash_password("mysecret")
        assert verify_password("wrong", hashed) is False

    def test_same_password_produces_different_hashes(self):
        assert hash_password("same") != hash_password("same")


class TestJWT:
    def test_access_token_payload(self):
        token = create_access_token(user_id=1, role="STUDENT", dept_id=10)
        payload = decode_access_token(token)
        assert payload["sub"] == "1"
        assert payload["role"] == "STUDENT"
        assert payload["dept_id"] == "10"
        assert payload["type"] == ACCESS_TOKEN_TYPE

    def test_access_token_null_dept_id(self):
        token = create_access_token(user_id=2, role="ADMIN", dept_id=None)
        assert decode_access_token(token)["dept_id"] is None

    def test_refresh_token_payload(self):
        token = create_refresh_token(user_id=5)
        payload = decode_refresh_token(token)
        assert payload["sub"] == "5"
        assert payload["type"] == REFRESH_TOKEN_TYPE

    def test_access_rejected_as_refresh(self):
        token = create_access_token(user_id=1, role="STUDENT", dept_id=None)
        with pytest.raises(JWTError):
            decode_refresh_token(token)

    def test_refresh_rejected_as_access(self):
        token = create_refresh_token(user_id=1)
        with pytest.raises(JWTError):
            decode_access_token(token)

    def test_tampered_token_raises_error(self):
        token = create_access_token(user_id=1, role="STUDENT", dept_id=None)
        with pytest.raises(JWTError):
            decode_access_token(token[:-5] + "XXXXX")
