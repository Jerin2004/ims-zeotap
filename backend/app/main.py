"""
Incident Management System - FastAPI Backend
Entry point for the application.
"""

import asyncio
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import signals, workitems, health
from app.core.config import settings
from app.core.rate_limiter import RateLimiter
from app.db.mongo import connect_mongo, disconnect_mongo
from app.db.postgres import connect_postgres, disconnect_postgres
from app.db.redis_client import connect_redis, disconnect_redis
from app.workers.signal_processor import SignalProcessor

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s - %(message)s")
logger = logging.getLogger(__name__)

signal_processor: SignalProcessor = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global signal_processor

    logger.info("Starting IMS backend...")

    # Connect to all databases
    await connect_mongo()
    await connect_postgres()
    await connect_redis()

    # Start signal processor worker
    signal_processor = SignalProcessor()
    await signal_processor.start()

    # Start throughput metrics logger
    asyncio.create_task(log_throughput_metrics(signal_processor))

    logger.info("IMS backend started successfully.")

    yield

    logger.info("Shutting down IMS backend...")
    await signal_processor.stop()
    await disconnect_mongo()
    await disconnect_postgres()
    await disconnect_redis()
    logger.info("IMS backend shut down.")


async def log_throughput_metrics(processor: SignalProcessor):
    """Print throughput metrics every 5 seconds."""
    while True:
        await asyncio.sleep(5)
        metrics = processor.get_metrics()
        logger.info(
            f"[METRICS] Signals/sec: {metrics['signals_per_sec']:.1f} | "
            f"Queue depth: {metrics['queue_depth']} | "
            f"Total processed: {metrics['total_processed']} | "
            f"Work items created: {metrics['work_items_created']}"
        )


app = FastAPI(
    title="Incident Management System",
    description="Mission-critical IMS for distributed stack monitoring",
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

# Include routers
app.include_router(signals.router, prefix="/api/v1/signals", tags=["signals"])
app.include_router(workitems.router, prefix="/api/v1/workitems", tags=["workitems"])
app.include_router(health.router, prefix="", tags=["health"])


def get_signal_processor() -> SignalProcessor:
    return signal_processor
