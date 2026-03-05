import logging
import secrets
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pythonjsonlogger import jsonlogger
from alembic import command
from alembic.config import Config

from app.config import get_settings
from app.db import engine
from app.services.vector_store_service import vector_store_service
from app.services import storage_service
from app.api.routes import auth, documents, chat, health, admin

settings = get_settings()

# Sentry init
if settings.sentry_dsn:
    import sentry_sdk
    from sentry_sdk.integrations.fastapi import FastApiIntegration
    from sentry_sdk.integrations.celery import CeleryIntegration

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        integrations=[FastApiIntegration(), CeleryIntegration()],
        traces_sample_rate=0.1,
        send_default_pii=False,
    )

# Configure JSON logging
handler = logging.StreamHandler()
handler.setFormatter(jsonlogger.JsonFormatter("%(asctime)s %(name)s %(levelname)s %(message)s"))
logging.basicConfig(level=logging.INFO, handlers=[handler])
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting up VBC Document Analysis System")

    alembic_cfg = Config("alembic.ini")
    command.upgrade(alembic_cfg, "head")
    logger.info("Database migrations applied")

    try:
        await storage_service.ensure_bucket()
        logger.info("MinIO bucket ready")
    except Exception as e:
        logger.warning("MinIO bucket setup failed (will retry on use): %s", e)

    try:
        await vector_store_service.ensure_collection()
    except Exception as e:
        logger.warning("Qdrant collection setup failed (will retry on use): %s", e)

    yield

    logger.info("Shutting down")
    await engine.dispose()


app = FastAPI(
    title="VBC Document Analysis System",
    description="Document processing and RAG-based chatbot for value-based healthcare contracts",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Secure /docs, /redoc, /openapi.json with HTTP Basic Auth
@app.middleware("http")
async def docs_basic_auth(request: Request, call_next):
    protected = {"/docs", "/redoc", "/openapi.json"}
    if request.url.path in protected:
        import base64
        auth_header = request.headers.get("authorization", "")
        if not auth_header.startswith("Basic "):
            return Response(
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="docs"'},
                content="Unauthorized",
            )
        try:
            decoded = base64.b64decode(auth_header[6:]).decode("utf-8")
            username, password = decoded.split(":", 1)
        except Exception:
            return Response(
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="docs"'},
                content="Unauthorized",
            )
        if not secrets.compare_digest(password, settings.docs_password):
            return Response(
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="docs"'},
                content="Invalid credentials",
            )
    return await call_next(request)


app.include_router(health.router, prefix="/api")
app.include_router(auth.router, prefix="/api")
app.include_router(documents.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
