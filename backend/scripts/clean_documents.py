"""
Dev script: wipe all documents for all users.

Cleans:
  - documents + contract_metadata rows from Postgres (CASCADE handles metadata)
  - all objects from the MinIO bucket
  - all points from the Qdrant collection

Usage (from backend/):
    uv run python scripts/clean_documents.py
"""

import sys
import os

# Allow importing app modules from backend/
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import boto3
from botocore.exceptions import ClientError
from qdrant_client import QdrantClient
from sqlalchemy import text

from app.config import get_settings
from app.db import sync_engine

settings = get_settings()


def confirm() -> bool:
    answer = input("This will delete ALL documents for ALL users. Continue? [y/N] ").strip().lower()
    return answer == "y"


def clean_postgres() -> int:
    with sync_engine.connect() as conn:
        result = conn.execute(text("DELETE FROM documents"))
        conn.commit()
        return result.rowcount


def clean_minio() -> int:
    s3 = boto3.client(
        "s3",
        endpoint_url=settings.minio_endpoint,
        aws_access_key_id=settings.minio_access_key,
        aws_secret_access_key=settings.minio_secret_key,
    )

    deleted = 0
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=settings.minio_bucket):
        objects = page.get("Contents", [])
        if not objects:
            continue
        s3.delete_objects(
            Bucket=settings.minio_bucket,
            Delete={"Objects": [{"Key": obj["Key"]} for obj in objects]},
        )
        deleted += len(objects)

    return deleted


def clean_qdrant() -> None:
    client = QdrantClient(host=settings.qdrant_host, port=settings.qdrant_port)
    if client.collection_exists(settings.qdrant_collection):
        client.delete_collection(settings.qdrant_collection)
        print(f"  Qdrant: collection '{settings.qdrant_collection}' dropped")
    else:
        print(f"  Qdrant: collection '{settings.qdrant_collection}' did not exist")


def main() -> None:
    if not confirm():
        print("Aborted.")
        return

    print("\nCleaning...")

    rows = clean_postgres()
    print(f"  Postgres: {rows} document row(s) deleted (metadata cascaded)")

    try:
        files = clean_minio()
        print(f"  MinIO: {files} file(s) deleted from bucket '{settings.minio_bucket}'")
    except ClientError as e:
        print(f"  MinIO: error — {e}")

    clean_qdrant()

    print("\nDone.")


if __name__ == "__main__":
    main()
