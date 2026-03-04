from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.services.vector_store_service import vector_store_service

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check(session: AsyncSession = Depends(get_db)):
    db_ok = False
    qdrant_ok = False

    try:
        await session.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        pass

    try:
        qdrant_ok = vector_store_service.check_health()
    except Exception:
        pass

    status = "ok" if db_ok and qdrant_ok else "degraded"
    return {"status": status, "db": db_ok, "qdrant": qdrant_ok}
