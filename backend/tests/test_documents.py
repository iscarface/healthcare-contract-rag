import uuid
import pytest
from unittest.mock import patch, AsyncMock
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document, DocumentType, ProcessingStatus
from app.models.user import User
from app.api import deps
from app.main import app


def make_user(email: str) -> User:
    return User(id=uuid.uuid4(), email=email, hashed_password="x")


@pytest.mark.integration
class TestDocumentUpload:
    async def test_upload_requires_auth(self, client: AsyncClient):
        response = await client.post(
            "/api/documents/upload",
            files={"file": ("test.pdf", b"%PDF-1.4 content", "application/pdf")},
        )
        assert response.status_code in (401, 403)

    async def test_upload_rejects_non_pdf(self, client: AsyncClient, db_session: AsyncSession):
        user = make_user("nopdf@example.com")
        db_session.add(user)
        await db_session.commit()

        app.dependency_overrides[deps.get_current_user] = lambda: user
        response = await client.post(
            "/api/documents/upload",
            files={"file": ("doc.txt", b"text content", "text/plain")},
        )
        app.dependency_overrides.pop(deps.get_current_user, None)

        assert response.status_code == 415

    async def test_upload_rejects_empty_file(self, client: AsyncClient, db_session: AsyncSession):
        user = make_user("emptytest@example.com")
        db_session.add(user)
        await db_session.commit()

        app.dependency_overrides[deps.get_current_user] = lambda: user

        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch("app.services.document_service.settings") as mock_settings:
                mock_settings.upload_dir = tmpdir
                mock_settings.max_upload_size_mb = 10

                response = await client.post(
                    "/api/documents/upload",
                    files={"file": ("empty.pdf", b"", "application/pdf")},
                )

        app.dependency_overrides.pop(deps.get_current_user, None)
        assert response.status_code in (400, 422)

    async def test_list_documents_requires_auth(self, client: AsyncClient):
        response = await client.get("/api/documents/")
        assert response.status_code in (401, 403)

    async def test_list_documents_returns_empty_for_new_user(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        user = make_user("list@example.com")
        db_session.add(user)
        await db_session.commit()

        app.dependency_overrides[deps.get_current_user] = lambda: user
        response = await client.get("/api/documents/")
        app.dependency_overrides.pop(deps.get_current_user, None)

        assert response.status_code == 200
        assert response.json() == []

    async def test_get_nonexistent_document_returns_404(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        user = make_user("notfound@example.com")
        db_session.add(user)
        await db_session.commit()

        app.dependency_overrides[deps.get_current_user] = lambda: user
        fake_id = uuid.uuid4()
        response = await client.get(f"/api/documents/{fake_id}")
        app.dependency_overrides.pop(deps.get_current_user, None)

        assert response.status_code == 404

    async def test_user_cannot_access_other_users_document(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        user1 = make_user("user1@example.com")
        user2 = make_user("user2@example.com")
        db_session.add_all([user1, user2])
        await db_session.commit()

        doc = Document(
            user_id=user1.id,
            filename="secret.pdf",
            file_path="/uploads/secret.pdf",
            document_type=DocumentType.contract,
            status=ProcessingStatus.completed,
        )
        db_session.add(doc)
        await db_session.commit()

        app.dependency_overrides[deps.get_current_user] = lambda: user2
        response = await client.get(f"/api/documents/{doc.id}")
        app.dependency_overrides.pop(deps.get_current_user, None)

        assert response.status_code == 404
