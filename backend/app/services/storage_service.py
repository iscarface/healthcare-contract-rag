import logging

import aioboto3
from botocore.exceptions import ClientError

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

_session = aioboto3.Session()


def _client():
    return _session.client(
        "s3",
        endpoint_url=settings.minio_endpoint,
        aws_access_key_id=settings.minio_access_key,
        aws_secret_access_key=settings.minio_secret_key,
    )


async def ensure_bucket() -> None:
    async with _client() as s3:
        try:
            await s3.head_bucket(Bucket=settings.minio_bucket)
        except ClientError:
            await s3.create_bucket(Bucket=settings.minio_bucket)
            logger.info("Created MinIO bucket: %s", settings.minio_bucket)


async def upload_file(key: str, content: bytes, content_type: str = "application/pdf") -> None:
    async with _client() as s3:
        await s3.put_object(
            Bucket=settings.minio_bucket,
            Key=key,
            Body=content,
            ContentType=content_type,
        )


async def download_file(key: str) -> bytes:
    async with _client() as s3:
        response = await s3.get_object(Bucket=settings.minio_bucket, Key=key)
        return await response["Body"].read()
