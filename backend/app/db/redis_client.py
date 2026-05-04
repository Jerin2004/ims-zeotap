"""
Redis client - hot-path cache for dashboard state.
"""

import json
import redis.asyncio as aioredis
from app.core.config import settings
import logging

logger = logging.getLogger(__name__)

_redis: aioredis.Redis = None

DASHBOARD_KEY = "ims:dashboard:state"
DEBOUNCE_KEY_PREFIX = "ims:debounce:"
TIMESERIES_KEY_PREFIX = "ims:ts:"


async def connect_redis():
    global _redis
    _redis = aioredis.from_url(settings.redis_url, decode_responses=True)
    await _redis.ping()
    logger.info("Redis connected.")


async def disconnect_redis():
    global _redis
    if _redis:
        await _redis.aclose()
    logger.info("Redis disconnected.")


def get_redis() -> aioredis.Redis:
    return _redis


async def get_debounce_count(component_id: str) -> int:
    """Get current signal count in the debounce window."""
    key = f"{DEBOUNCE_KEY_PREFIX}{component_id}"
    val = await _redis.get(key)
    return int(val) if val else 0


async def increment_debounce(component_id: str, window_seconds: int) -> int:
    """Increment debounce counter. Returns new count."""
    key = f"{DEBOUNCE_KEY_PREFIX}{component_id}"
    pipe = _redis.pipeline()
    pipe.incr(key)
    pipe.expire(key, window_seconds)
    results = await pipe.execute()
    return results[0]


async def get_work_item_for_component(component_id: str) -> str | None:
    """Get active work_item_id for a component."""
    return await _redis.get(f"ims:active_wi:{component_id}")


async def set_work_item_for_component(component_id: str, work_item_id: str, ttl: int = 300):
    await _redis.set(f"ims:active_wi:{component_id}", work_item_id, ex=ttl)


async def clear_work_item_for_component(component_id: str):
    await _redis.delete(f"ims:active_wi:{component_id}")
    await _redis.delete(f"{DEBOUNCE_KEY_PREFIX}{component_id}")


async def cache_dashboard(data: dict):
    await _redis.set(DASHBOARD_KEY, json.dumps(data, default=str), ex=10)


async def get_cached_dashboard() -> dict | None:
    val = await _redis.get(DASHBOARD_KEY)
    return json.loads(val) if val else None


async def record_signal_timeseries():
    """Increment per-minute signal counter for aggregation."""
    import time
    bucket = int(time.time() // 60) * 60   # floor to minute
    key = f"{TIMESERIES_KEY_PREFIX}{bucket}"
    await _redis.incr(key)
    await _redis.expire(key, 3600)  # keep 1 hour of buckets
