"""
MongoDB async client - used as the raw signal data lake.
"""

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorCollection
from app.core.config import settings
import logging

logger = logging.getLogger(__name__)

_client: AsyncIOMotorClient = None
_collection: AsyncIOMotorCollection = None


async def connect_mongo():
    global _client, _collection
    _client = AsyncIOMotorClient(settings.mongo_url)
    db = _client[settings.mongo_db]
    _collection = db[settings.mongo_collection]
    # Create indexes for query performance
    await _collection.create_index("component_id")
    await _collection.create_index("timestamp")
    await _collection.create_index("work_item_id")
    logger.info("MongoDB connected.")


async def disconnect_mongo():
    global _client
    if _client:
        _client.close()
    logger.info("MongoDB disconnected.")


def get_signals_collection() -> AsyncIOMotorCollection:
    return _collection
