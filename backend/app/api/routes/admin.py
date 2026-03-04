import logging

import aioboto3
from fastapi import APIRouter, Depends, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_superuser
from app.config import get_settings
from app.db import get_db
from app.models.user import User
from app.services.vector_store_service import vector_store_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["admin"])
settings = get_settings()


class CleanResult(BaseModel):
    deleted_documents: int
    deleted_files: int
    qdrant_collection_reset: bool


@router.delete(
    "/documents",
    response_model=CleanResult,
    status_code=status.HTTP_200_OK,
    summary="Delete all documents for all users",
)
async def clean_all_documents(
    session: AsyncSession = Depends(get_db),
    _: User = Depends(require_superuser),
) -> CleanResult:
    result = await session.execute(text("DELETE FROM documents"))
    await session.commit()
    deleted_documents = result.rowcount

    deleted_files = await _delete_minio_objects()

    await _reset_qdrant_collection()

    logger.info(
        "Admin clean: %d documents, %d files, Qdrant reset",
        deleted_documents,
        deleted_files,
    )
    return CleanResult(
        deleted_documents=deleted_documents,
        deleted_files=deleted_files,
        qdrant_collection_reset=True,
    )


async def _delete_minio_objects() -> int:
    s3_session = aioboto3.Session()
    deleted = 0
    async with s3_session.client(
        "s3",
        endpoint_url=settings.minio_endpoint,
        aws_access_key_id=settings.minio_access_key,
        aws_secret_access_key=settings.minio_secret_key,
    ) as s3:
        paginator = s3.get_paginator("list_objects_v2")
        async for page in paginator.paginate(Bucket=settings.minio_bucket):
            objects = page.get("Contents", [])
            if not objects:
                continue
            await s3.delete_objects(
                Bucket=settings.minio_bucket,
                Delete={"Objects": [{"Key": obj["Key"]} for obj in objects]},
            )
            deleted += len(objects)
    return deleted


async def _reset_qdrant_collection() -> None:
    client = vector_store_service._get_client()
    if client.collection_exists(settings.qdrant_collection):
        client.delete_collection(settings.qdrant_collection)
    await vector_store_service.ensure_collection()
