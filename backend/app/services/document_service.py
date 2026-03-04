import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, Session

from app.config import get_settings
from app.models.document import Document, ProcessingStatus, DocumentType
from app.services import storage_service

logger = logging.getLogger(__name__)
settings = get_settings()

ALLOWED_EXTENSIONS = {".pdf"}


def validate_upload_file(file: UploadFile) -> None:
    if not file.filename:
        raise ValueError("Filename is required")

    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise TypeError(f"Only PDF files are accepted, got: {ext or 'no extension'}")


async def save_upload_file(file: UploadFile, user_id: str) -> tuple[str, int]:
    content = await file.read()
    file_size = len(content)

    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if file_size == 0:
        raise ValueError("Uploaded file is empty")
    if file_size > max_bytes:
        raise ValueError(
            f"File size {file_size / 1024 / 1024:.1f}MB exceeds limit of {settings.max_upload_size_mb}MB"
        )

    object_key = f"{uuid.uuid4()}_{file.filename}"
    await storage_service.upload_file(object_key, content)

    return object_key, file_size


async def create_document(
    user_id: uuid.UUID,
    filename: str,
    file_path: str,
    session: AsyncSession,
) -> Document:
    result = await session.execute(
        select(Document).where(
            Document.user_id == user_id,
            Document.filename == filename,
            Document.status != ProcessingStatus.failed,
        )
    )
    existing = result.scalar_one_or_none()
    if existing:
        raise FileExistsError(f"Document '{filename}' already exists")

    doc = Document(
        user_id=user_id,
        filename=filename,
        file_path=file_path,
        status=ProcessingStatus.pending,
        document_type=DocumentType.unknown,
    )
    session.add(doc)
    await session.commit()
    await session.refresh(doc, ["metadata_record"])
    return doc


async def get_document(
    doc_id: uuid.UUID, user_id: uuid.UUID, session: AsyncSession
) -> Optional[Document]:
    result = await session.execute(
        select(Document)
        .options(selectinload(Document.metadata_record))
        .where(Document.id == doc_id, Document.user_id == user_id)
    )
    return result.scalar_one_or_none()


async def list_documents(user_id: uuid.UUID, session: AsyncSession) -> list[Document]:
    result = await session.execute(
        select(Document)
        .options(selectinload(Document.metadata_record))
        .where(Document.user_id == user_id)
        .order_by(Document.uploaded_at.desc())
    )
    return list(result.scalars().all())


async def update_status(
    doc_id: uuid.UUID,
    status: ProcessingStatus,
    session: AsyncSession,
    error_message: Optional[str] = None,
) -> None:
    result = await session.execute(select(Document).where(Document.id == doc_id))
    doc = result.scalar_one_or_none()
    if doc:
        doc.status = status
        doc.error_message = error_message
        if status == ProcessingStatus.completed:
            doc.processed_at = datetime.now(timezone.utc)
        await session.commit()


def update_status_sync(
    doc_id: uuid.UUID,
    status: ProcessingStatus,
    session: Session,
    error_message: Optional[str] = None,
) -> None:
    doc = session.execute(select(Document).where(Document.id == doc_id)).scalar_one_or_none()
    if doc:
        doc.status = status
        doc.error_message = error_message
        if status == ProcessingStatus.completed:
            doc.processed_at = datetime.now(timezone.utc)
        session.commit()
