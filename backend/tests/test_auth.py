import pytest
from datetime import timedelta

from app.services.auth_service import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token,
)


@pytest.mark.unit
class TestPasswordHashing:
    def test_hash_password_returns_string(self):
        hashed = hash_password("mysecret")
        assert isinstance(hashed, str)
        assert hashed != "mysecret"

    def test_verify_correct_password(self):
        hashed = hash_password("mysecret")
        assert verify_password("mysecret", hashed) is True

    def test_reject_wrong_password(self):
        hashed = hash_password("mysecret")
        assert verify_password("wrongpassword", hashed) is False

    def test_different_passwords_produce_different_hashes(self):
        h1 = hash_password("password1")
        h2 = hash_password("password1")
        assert h1 != h2  # bcrypt includes random salt


@pytest.mark.unit
class TestJWT:
    def test_create_and_decode_valid_token(self):
        token = create_access_token("user-123")
        user_id = decode_access_token(token)
        assert user_id == "user-123"

    def test_decode_invalid_token_returns_none(self):
        result = decode_access_token("not.a.valid.token")
        assert result is None

    def test_decode_tampered_token_returns_none(self):
        token = create_access_token("user-123")
        tampered = token[:-5] + "xxxxx"
        result = decode_access_token(tampered)
        assert result is None

    def test_decode_empty_string_returns_none(self):
        result = decode_access_token("")
        assert result is None
