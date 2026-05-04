"""
Token-bucket rate limiter for the signal ingestion API.
Thread-safe via asyncio lock.
"""

import asyncio
import time
from collections import defaultdict


class RateLimiter:
    """Per-client token bucket rate limiter."""

    def __init__(self, rate: int, burst: int = None):
        self.rate = rate                        # tokens per second
        self.burst = burst or rate * 2          # max burst
        self._buckets: dict[str, dict] = defaultdict(self._new_bucket)
        self._lock = asyncio.Lock()

    def _new_bucket(self) -> dict:
        return {"tokens": self.burst, "last_refill": time.monotonic()}

    async def is_allowed(self, client_id: str = "global") -> bool:
        async with self._lock:
            bucket = self._buckets[client_id]
            now = time.monotonic()
            elapsed = now - bucket["last_refill"]
            # Refill tokens
            bucket["tokens"] = min(
                self.burst,
                bucket["tokens"] + elapsed * self.rate
            )
            bucket["last_refill"] = now

            if bucket["tokens"] >= 1:
                bucket["tokens"] -= 1
                return True
            return False

    async def consume(self, client_id: str = "global", tokens: int = 1) -> bool:
        """Consume multiple tokens at once (for batch ingestion)."""
        async with self._lock:
            bucket = self._buckets[client_id]
            now = time.monotonic()
            elapsed = now - bucket["last_refill"]
            bucket["tokens"] = min(
                self.burst,
                bucket["tokens"] + elapsed * self.rate
            )
            bucket["last_refill"] = now

            if bucket["tokens"] >= tokens:
                bucket["tokens"] -= tokens
                return True
            return False


# Global rate limiter instance
_rate_limiter: RateLimiter = None


def get_rate_limiter() -> RateLimiter:
    global _rate_limiter
    if _rate_limiter is None:
        from app.core.config import settings
        _rate_limiter = RateLimiter(
            rate=settings.rate_limit_per_second,
            burst=settings.rate_limit_per_second * 3
        )
    return _rate_limiter
