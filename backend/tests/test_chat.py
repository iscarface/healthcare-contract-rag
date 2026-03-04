import uuid
import pytest
from unittest.mock import AsyncMock, patch
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.models.conversation import Conversation, Message, MessageRole
from app.api import deps
from app.main import app


def make_user(email: str) -> User:
    return User(id=uuid.uuid4(), email=email, hashed_password="x")


@pytest.mark.integration
class TestChatEndpoints:
    async def test_list_conversations_requires_auth(self, client: AsyncClient):
        response = await client.get("/api/chat/conversations")
        assert response.status_code in (401, 403)

    async def test_list_conversations_empty_for_new_user(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        user = make_user("chatuser@example.com")
        db_session.add(user)
        await db_session.commit()

        app.dependency_overrides[deps.get_current_user] = lambda: user
        response = await client.get("/api/chat/conversations")
        app.dependency_overrides.pop(deps.get_current_user, None)

        assert response.status_code == 200
        assert response.json() == []

    async def test_get_history_returns_404_for_nonexistent_conversation(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        user = make_user("histuser@example.com")
        db_session.add(user)
        await db_session.commit()

        app.dependency_overrides[deps.get_current_user] = lambda: user
        response = await client.get(f"/api/chat/{uuid.uuid4()}/history")
        app.dependency_overrides.pop(deps.get_current_user, None)

        assert response.status_code == 404

    async def test_conversation_isolation_between_users(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        user1 = make_user("isolation1@example.com")
        user2 = make_user("isolation2@example.com")
        db_session.add_all([user1, user2])
        await db_session.commit()

        conv = Conversation(user_id=user1.id, title="User1's conv")
        db_session.add(conv)
        await db_session.commit()

        app.dependency_overrides[deps.get_current_user] = lambda: user2
        response = await client.get(f"/api/chat/{conv.id}/history")
        app.dependency_overrides.pop(deps.get_current_user, None)

        assert response.status_code == 404

    async def test_chat_requires_auth(self, client: AsyncClient):
        response = await client.post("/api/chat", json={"message": "Hello"})
        assert response.status_code in (401, 403)

    async def test_chat_rejects_empty_message(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        user = make_user("emptymsg@example.com")
        db_session.add(user)
        await db_session.commit()

        app.dependency_overrides[deps.get_current_user] = lambda: user
        response = await client.post("/api/chat", json={"message": "   "})
        app.dependency_overrides.pop(deps.get_current_user, None)

        assert response.status_code == 400

    async def test_get_conversation_history_returns_messages(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        user = make_user("histmsg@example.com")
        db_session.add(user)
        await db_session.commit()

        conv = Conversation(user_id=user.id, title="Test conv")
        db_session.add(conv)
        await db_session.commit()

        msg1 = Message(conversation_id=conv.id, role=MessageRole.user, content="Hello")
        msg2 = Message(conversation_id=conv.id, role=MessageRole.assistant, content="Hi there")
        db_session.add_all([msg1, msg2])
        await db_session.commit()

        app.dependency_overrides[deps.get_current_user] = lambda: user
        response = await client.get(f"/api/chat/{conv.id}/history")
        app.dependency_overrides.pop(deps.get_current_user, None)

        assert response.status_code == 200
        data = response.json()
        assert data["conversation_id"] == str(conv.id)
        assert len(data["messages"]) == 2
        assert data["messages"][0]["role"] == "user"
        assert data["messages"][0]["content"] == "Hello"
        assert data["messages"][1]["role"] == "assistant"
