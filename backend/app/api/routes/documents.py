import logging
import uuid
from typing import List

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db import get_db
from app.models.user import User
from app.schemas.document import DocumentResponse, DocumentStatusResponse, BatchUploadResponse, BatchUploadItemResult
from app.services import document_service
from app.tasks.document_tasks import process_document

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    try:
        document_service.validate_upload_file(file)
    except TypeError as e:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(e))

    try:
        file_path, _ = await document_service.save_upload_file(file, str(current_user.id))
    except ValueError as e:
        msg = str(e)
        if "exceeds limit" in msg:
            raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=msg)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=msg)

    try:
        doc = await document_service.create_document(
            user_id=current_user.id,
            filename=file.filename,
            file_path=file_path,
            session=session,
        )
    except FileExistsError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))

    process_document.delay(str(doc.id), file_path)
    return doc


@router.post("/upload-batch", response_model=BatchUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_batch(
    files: List[UploadFile] = File(...),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    results: list[BatchUploadItemResult] = []
    for file in files:
        try:
            document_service.validate_upload_file(file)
            file_path, _ = await document_service.save_upload_file(file, str(current_user.id))
            doc = await document_service.create_document(
                user_id=current_user.id,
                filename=file.filename,
                file_path=file_path,
                session=session,
            )
            process_document.delay(str(doc.id), file_path)
            results.append(BatchUploadItemResult(
                filename=file.filename or "unknown",
                success=True,
                document=DocumentResponse.model_validate(doc),
            ))
        except Exception as e:
            results.append(BatchUploadItemResult(
                filename=file.filename or "unknown",
                success=False,
                error=str(e),
            ))

    return BatchUploadResponse(results=results)


@router.get("/", response_model=List[DocumentResponse])
async def list_documents(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    return await document_service.list_documents(current_user.id, session)


@router.get("/{doc_id}", response_model=DocumentResponse)
async def get_document(
    doc_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    doc = await document_service.get_document(doc_id, current_user.id, session)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return doc


@router.get("/{doc_id}/status", response_model=DocumentStatusResponse)
async def get_document_status(
    doc_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    doc = await document_service.get_document(doc_id, current_user.id, session)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return doc
