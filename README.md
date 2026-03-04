# VBC Document Analysis System

A document processing and RAG-based chatbot for value-based healthcare contracts (VBCs). Upload PDF contracts, have them automatically classified and indexed, then ask natural language questions about them.

## Architecture

```
                    ┌──────────────────┐
                    │  Nginx :8080     │  single entry point
                    └────────┬─────────┘
                 ┌───────────┴───────────┐
          /api/* │                       │ /
    ┌────────────▼──────────┐   ┌────────▼──────────┐
    │  FastAPI Backend :8000│   │ React Frontend    │
    │  LangChain LCEL       │   │ Vite + TypeScript │
    │  SSE Streaming        │   │ Tailwind CSS      │
    └──────┬────────┬───────┘   └───────────────────┘
           │        │
           │   ┌────▼─────────┐
           │   │ Redis :6379  │  Celery broker + result backend
           │   └────┬─────────┘
           │        │
           │   ┌────▼──────────────┐
           │   │  Celery Worker    │  document processing
           │   │  (PDF → LLM →     │  (isolated process,
           │   │   Qdrant ingest)  │   auto-retries)
           │   └────┬──────────────┘
           │        │
    ┌──────▼──┐  ┌──▼───────────┐
    │ Qdrant  │  │ PostgreSQL   │
    │ Vectors │  │ Metadata +   │
    │ :6333   │  │ Chat History │
    └─────────┘  └──────────────┘
```

## Quick Start

```bash
# 1. Copy environment file and fill in your OpenAI API key
cp .env.example .env
# Edit .env: set OPENAI_API_KEY and JWT_SECRET_KEY

# 2. Start all services
docker compose up --build

# 3. Open the app
open http://localhost:8080
```

The app will be available at `http://localhost:8080`. Register an account, upload PDF contracts, and start querying them.

Swagger API docs: `http://localhost:8080/docs`

## Development Setup

### Backend

```bash
cd backend
uv sync
uv run uvicorn app.main:app --reload
```

In a separate terminal, start the Celery worker:

```bash
cd backend
uv run celery -A app.worker worker --loglevel=info
```

Requires PostgreSQL, Qdrant, MinIO, and Redis. Start them all with:

```bash
docker compose up vbc-postgres vbc-qdrant vbc-minio vbc-redis
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

## Running Tests

### Backend unit tests (no external services required)

```bash
cd backend
uv run pytest -m unit -v
```

### Backend integration tests (requires SQLite in-memory, no external services)

```bash
cd backend
uv run pytest -m integration -v
```

### All backend tests except evaluations

```bash
cd backend
uv run pytest -m "not eval" -v
```

### RAGAS evaluations (requires OpenAI API key + running services with indexed documents)

```bash
cd backend
uv run pytest -m eval -v
```

### Frontend tests

```bash
cd frontend
npm test
```

## AI Tool Choices

### LangChain (LCEL)
Used for the entire AI pipeline using the modern LangChain Expression Language (LCEL):
- `PDFPlumberLoader` for PDF text extraction — produces LangChain `Document` objects natively
- `ChatOpenAI.with_structured_output()` for document classification and metadata extraction — type-safe Pydantic output
- `RecursiveCharacterTextSplitter` for chunking — respects sentence/paragraph boundaries
- LCEL pipe operator (`|`) for composable, readable chains
- No deprecated `LLMChain` or `ConversationBufferWindowMemory`

### OpenAI
- `gpt-4o-mini` for chat and extraction — cost-efficient, sufficient quality for contract analysis
- `text-embedding-3-small` — 1536-dimension embeddings, good balance of quality and cost for 20 documents

### Qdrant
Production-grade vector database with:
- Native payload filtering for multi-user data isolation (`user_id` filter on every query)
- COSINE distance metric for semantic similarity
- Persistent Docker volume, REST + gRPC support
- `langchain-qdrant` integration for seamless LangChain compatibility

### PostgreSQL
Used for structured data (contract metadata) and chat history (Conversation + Message models). Async access via `asyncpg` + SQLAlchemy 2.0 async ORM. Tables auto-created on startup via `Base.metadata.create_all`.

### SSE Streaming
Chat responses stream token-by-token using `sse-starlette` + `EventSourceResponse`. Nginx is configured with `proxy_buffering off` for the `/api/chat` location so tokens reach the browser in real-time.

### Celery + Redis
Document processing (PDF parse → LLM classify → LLM extract → Qdrant ingest) runs as a Celery task in a dedicated worker process, with Redis as both broker and result backend:
- **Persistence** — tasks survive API server restarts; Redis holds the queue until the worker picks them up
- **Retries** — automatic exponential backoff (up to 3 retries, max 5 min delay) for transient failures (e.g. OpenAI timeouts)
- **Isolation** — heavy CPU/memory work (PDF parsing, LLM calls) runs in a separate process, keeping the API responsive
- `acks_late=True` — message is only removed from the queue after the task completes; a worker crash requeues the task automatically
- `worker_prefetch_multiplier=1` — one task at a time per worker to avoid hoarding
- **Async/sync DB split** — the task function uses a sync psycopg2 session for failure status writes (avoiding asyncpg/fork event-loop issues); the processing pipeline runs inside `asyncio.run()` with a NullPool async engine
- **Hot reload** — in Docker the worker is launched via `watchfiles`, so it restarts automatically on any `.py` change (same as uvicorn `--reload`)

### flashrank (optional reranking)
Lightweight (~4MB, CPU, no PyTorch) cross-encoder reranker. Enable with `ENABLE_RERANKING=true`. Dramatically improves context precision over embedding-only retrieval at minimal latency cost.

### LangSmith
Zero-code-change observability. Set `LANGCHAIN_TRACING_V2=true` and `LANGCHAIN_API_KEY` to automatically trace all LLM calls, chain executions, and retriever queries. Invaluable for debugging retrieval quality.

### RAGAS
Industry-standard RAG evaluation framework. Measures faithfulness, answer relevancy, context precision, and context recall against manually curated ground-truth Q&A pairs from the contract dataset.

## Project Structure

```
backend/
  app/
    main.py                 # FastAPI app with lifespan (DB + Qdrant init)
    config.py               # Pydantic Settings (reads .env)
    db.py                   # Async engine + AsyncSessionLocal (FastAPI) and sync engine + SyncSessionLocal (Celery)
    worker.py               # Celery app instance (Redis broker + backend)
    models/                 # ORM models (User, Document, ContractMetadata, Conversation, Message)
    schemas/                # Pydantic request/response schemas
    tasks/
      document_tasks.py     # Celery task: owns DB session, retries, failure handling
    services/
      auth_service.py       # bcrypt hashing, JWT creation/verification
      document_service.py   # file validation, upload, listing
      processing_service.py # LCEL classification + extraction + chunking + Qdrant storage
      vector_store_service.py # Qdrant operations (search with user_id filter)
      chat_service.py       # LCEL RAG chain, SSE streaming, chat history
    api/
      routes/               # Thin HTTP handlers (auth, documents, chat, health, admin)
      deps.py               # get_current_user and require_superuser FastAPI dependencies
  tests/                    # Unit + integration tests
  evals/                    # RAGAS evaluations
  scripts/
    clean_documents.py      # Dev script: wipe all documents/files/vectors (run via scripts/clean_documents.sh)

frontend/
  src/
    types/api.ts            # TypeScript interfaces for all API types
    api/client.ts           # Axios instance with JWT interceptor
    context/AuthContext.tsx # Auth state management
    components/             # LoginForm, RegisterForm, DocumentUpload, DocumentList, ChatInterface, ErrorBoundary

nginx/
  nginx.conf               # Reverse proxy with SSE support

docker-compose.yml          # 8 services: postgres, qdrant, minio, redis, backend, celery-worker, frontend, nginx
scripts/
  clean_documents.sh        # Runs clean_documents.py inside the vbc-backend container
```
