# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

RAG (Retrieval-Augmented Generation) system for value-based healthcare contracts. Processes PDF contracts via an AI pipeline (classification, metadata extraction, vector indexing), then exposes a streaming RAG chat interface.

## Stack

- **Backend**: FastAPI, SQLAlchemy async, asyncpg (PostgreSQL)
- **AI pipeline**: LangChain LCEL, `gpt-4o-mini`, `text-embedding-3-small`
- **Vector store**: Qdrant (langchain-qdrant integration)
- **Object storage**: MinIO (aioboto3)
- **Task queue**: Celery 5 with Redis broker + result backend
- **Frontend**: React, Vite, TypeScript, Tailwind CSS
- **Package manager**: uv (backend), npm (frontend)

## Document Processing Flow

Upload → FastAPI saves file to MinIO + creates DB record (`pending`) → `process_document.delay()` enqueues Celery task → worker picks up task → status set to `processing` → PDF parsed (pdfplumber) → LLM classifies document type → LLM extracts contract metadata → text chunked and stored in Qdrant → status set to `completed`. On any failure: status set to `failed` with error message, Celery retries up to 3 times with exponential backoff.

## Key Files

- `backend/app/worker.py` — Celery app instance
- `backend/app/tasks/document_tasks.py` — Celery task: uses sync psycopg2 session for failure status writes; runs the async processing pipeline via `asyncio.run()` with a NullPool async engine to avoid event-loop/fork issues
- `backend/app/services/processing_service.py` — core async pipeline logic (no error handling — exceptions propagate to the task)
- `backend/app/services/document_service.py` — DB operations for documents; has both async (`update_status`) and sync (`update_status_sync`) variants
- `backend/app/db.py` — both async engine + `AsyncSessionLocal` (for FastAPI) and sync engine + `SyncSessionLocal` (for Celery, uses psycopg2)
- `backend/app/api/deps.py` — `get_current_user` and `require_superuser` FastAPI dependencies
- `backend/app/api/routes/admin.py` — admin-only endpoints (guarded by `require_superuser`); `DELETE /api/admin/documents` wipes all documents across all users
- `backend/scripts/clean_documents.py` — dev script; run inside the backend container via `scripts/clean_documents.sh`

## Environment Variables

All services require these in `.env` (see `.env.example`):
- `OPENAI_API_KEY`, `JWT_SECRET_KEY`
- `DATABASE_URL`, `QDRANT_HOST`, `QDRANT_PORT`, `QDRANT_COLLECTION`
- `MINIO_ENDPOINT`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`, `MINIO_BUCKET`
- `REDIS_URL` — broker and result backend for Celery (default: `redis://vbc-redis:6379/0`)
- `ENABLE_RERANKING` — optional flashrank reranking (default: false)
- `ADMIN_EMAIL` — email address granted access to admin endpoints (default: `pochechyev@gmail.com`)

## Running Locally

### With Docker

```bash
docker compose up
```

### Without Docker

```bash
# Note
# You should have run postgres, qdrant, minio and redis

# API server
cd backend && uv run uvicorn app.main:app --reload

# Celery worker (separate terminal)
cd backend && uv run celery -A app.worker worker --loglevel=info

# Frontend (separate terminal)
cd frontend && npm install && npm run dev
```
