import pytest
from pydantic import ValidationError
from app.schemas.auth import RegisterRequest, LoginRequest
from app.schemas.chat import ChatRequest


@pytest.mark.unit
class TestAuthSchemas:
    def test_register_valid(self):
        req = RegisterRequest(email="user@example.com", password="secret123")
        assert req.email == "user@example.com"

    def test_register_invalid_email(self):
        with pytest.raises(ValidationError):
            RegisterRequest(email="not-an-email", password="secret123")

    def test_login_valid(self):
        req = LoginRequest(email="user@example.com", password="pass")
        assert req.email == "user@example.com"

    def test_login_missing_fields(self):
        with pytest.raises(ValidationError):
            LoginRequest(email="user@example.com")  # type: ignore


@pytest.mark.unit
class TestChatSchemas:
    def test_chat_request_with_message(self):
        req = ChatRequest(message="Hello")
        assert req.message == "Hello"
        assert req.conversation_id is None

    def test_chat_request_with_conversation_id(self):
        req = ChatRequest(message="Follow up", conversation_id="conv-123")
        assert req.conversation_id == "conv-123"

    def test_chat_request_empty_message_allowed_by_schema(self):
        req = ChatRequest(message="")
        assert req.message == ""
