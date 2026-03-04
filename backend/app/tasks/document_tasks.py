import asyncio
import logging
import uuid

from celery import Task
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import NullPool

from app.worker import celery_app

logger = logging.getLogger(__name__)


class DocumentProcessingTask(Task):
    abstract = True

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        doc_id_str = args[0] if args else kwargs.get("doc_id")
        logger.error(
            "Document processing task %s failed permanently for doc %s: %s",
            task_id,
            doc_id_str,
            exc,
        )


@celery_app.task(
    bind=True,
    base=DocumentProcessingTask,
    name="app.tasks.document_tasks.process_document",
    max_retries=3,
    default_retry_delay=60,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
    acks_late=True,
)
def process_document(self: Task, doc_id: str, file_path: str) -> None:
    from app.db import SyncSessionLocal
    from app.models.document import ProcessingStatus
    from app.services.document_service import update_status_sync

    try:
        asyncio.run(_process(doc_id, file_path))
    except Exception as exc:
        logger.exception("Document %s processing failed: %s", doc_id, exc)
        with SyncSessionLocal() as session:
            update_status_sync(
                uuid.UUID(doc_id),
                ProcessingStatus.failed,
                session,
                error_message=str(exc),
            )
        raise


async def _process(doc_id: str, file_path: str) -> None:
    from app.config import get_settings
    from app.services.processing_service import process_document as _do_process

    # NullPool avoids inheriting stale asyncpg connections from the forked
    # parent process — each asyncio.run() gets a fresh connection on its own loop.
    settings = get_settings()
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        async with session_factory() as session:
            await _do_process(uuid.UUID(doc_id), file_path, session)
    finally:
        await engine.dispose()
