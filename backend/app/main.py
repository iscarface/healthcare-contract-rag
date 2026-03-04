import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pythonjsonlogger import jsonlogger

from app.db import engine, Base
from app.services.vector_store_service import vector_store_service
from app.services import storage_service
from app.api.routes import auth, documents, chat, health, admin

# Configure JSON logging
handler = logging.StreamHandler()
handler.setFormatter(jsonlogger.JsonFormatter("%(asctime)s %(name)s %(levelname)s %(message)s"))
logging.basicConfig(level=logging.INFO, handlers=[handler])
logger = logging.getLogger(__name__)

# Import all models so Base.metadata knows about them
import app.models  # noqa: F401, E402


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting up VBC Document Analysis System")

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables created/verified")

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

app.include_router(health.router, prefix="/api")
app.include_router(auth.router, prefix="/api")
app.include_router(documents.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
