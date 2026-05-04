"""
Health check endpoint.
"""

from fastapi import APIRouter
from app.db.redis_client import get_redis
from app.db.mongo import get_signals_collection
import logging

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/health")
async def health_check():
    """System health probe. Checks connectivity to all backing services."""
    status = {"status": "ok", "services": {}}

    # Redis
    try:
        await get_redis().ping()
        status["services"]["redis"] = "ok"
    except Exception as e:
        status["services"]["redis"] = f"error: {e}"
        status["status"] = "degraded"

    # MongoDB
    try:
        col = get_signals_collection()
        await col.database.client.admin.command("ping")
        status["services"]["mongo"] = "ok"
    except Exception as e:
        status["services"]["mongo"] = f"error: {e}"
        status["status"] = "degraded"

    # PostgreSQL
    try:
        from app.db.postgres import get_session
        async with get_session() as session:
            await session.execute(__import__("sqlalchemy").text("SELECT 1"))
        status["services"]["postgres"] = "ok"
    except Exception as e:
        status["services"]["postgres"] = f"error: {e}"
        status["status"] = "degraded"

    return status
