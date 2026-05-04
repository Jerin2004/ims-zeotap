"""
Signal Processor Worker.
- Accepts signals from the API into an asyncio.Queue (backpressure buffer)
- Batches and flushes to MongoDB
- Applies debounce logic and creates Work Items in PostgreSQL
- Tracks throughput metrics
"""

import asyncio
import time
import uuid
import logging
from datetime import datetime
from collections import defaultdict

from app.core.config import settings
from app.core.alerting import get_alert_strategy
from app.db.mongo import get_signals_collection
from app.db.postgres import get_session
from app.db.redis_client import (
    increment_debounce,
    get_work_item_for_component,
    set_work_item_for_component,
    record_signal_timeseries,
)
from app.models.orm import WorkItem

logger = logging.getLogger(__name__)


class SignalProcessor:
    """
    Producer-Consumer pattern.
    API → asyncio.Queue → Worker coroutines → MongoDB + PostgreSQL
    """

    def __init__(self):
        self._queue: asyncio.Queue = asyncio.Queue(maxsize=settings.max_queue_size)
        self._running = False
        self._tasks: list[asyncio.Task] = []

        # Metrics
        self._total_processed = 0
        self._work_items_created = 0
        self._window_count = 0
        self._window_start = time.monotonic()

    async def enqueue(self, signal: dict) -> bool:
        """Non-blocking enqueue. Returns False if queue is full (backpressure)."""
        try:
            self._queue.put_nowait(signal)
            return True
        except asyncio.QueueFull:
            logger.warning("Signal queue full — backpressure applied, signal dropped.")
            return False

    async def enqueue_batch(self, signals: list[dict]) -> int:
        """Enqueue multiple signals. Returns count accepted."""
        accepted = 0
        for sig in signals:
            if await self.enqueue(sig):
                accepted += 1
        return accepted

    async def start(self):
        self._running = True
        # Spawn multiple consumer workers for parallelism
        for i in range(4):
            task = asyncio.create_task(self._consume(worker_id=i))
            self._tasks.append(task)
        logger.info("Signal processor started with 4 workers.")

    async def stop(self):
        self._running = False
        # Drain remaining items
        await self._queue.join()
        for task in self._tasks:
            task.cancel()
        logger.info("Signal processor stopped.")

    async def _consume(self, worker_id: int):
        """Worker coroutine - batches signals and persists them."""
        logger.info(f"Worker {worker_id} started.")
        batch = []

        while self._running or not self._queue.empty():
            try:
                # Collect a batch within flush_interval
                deadline = time.monotonic() + settings.worker_flush_interval
                while time.monotonic() < deadline and len(batch) < settings.worker_batch_size:
                    try:
                        signal = self._queue.get_nowait()
                        batch.append(signal)
                        self._queue.task_done()
                    except asyncio.QueueEmpty:
                        await asyncio.sleep(0.01)

                if batch:
                    await self._flush_batch(batch)
                    batch = []

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Worker {worker_id} error: {e}", exc_info=True)
                await asyncio.sleep(1)  # Back off on error

        logger.info(f"Worker {worker_id} stopped.")

    async def _flush_batch(self, batch: list[dict]):
        """Persist batch to Mongo and handle debounce → Work Item creation."""
        now = datetime.utcnow()

        # Group by component_id for debounce logic
        by_component: dict[str, list[dict]] = defaultdict(list)
        for signal in batch:
            by_component[signal["component_id"]].append(signal)

        # Determine Work Item assignments
        component_wi_map: dict[str, str] = {}
        for component_id, signals in by_component.items():
            wi_id = await self._get_or_create_work_item(component_id, signals)
            component_wi_map[component_id] = wi_id

        # Tag signals with work_item_id and persist to MongoDB with retry
        tagged = []
        for signal in batch:
            signal["work_item_id"] = component_wi_map.get(signal["component_id"])
            signal["ingested_at"] = now
            tagged.append(signal)

        await self._persist_mongo_with_retry(tagged)

        # Update signal counts in PostgreSQL
        await self._update_signal_counts(component_wi_map, by_component)

        # Record timeseries
        await record_signal_timeseries()

        # Update metrics
        self._total_processed += len(batch)
        self._window_count += len(batch)

    async def _get_or_create_work_item(self, component_id: str, signals: list[dict]) -> str:
        """Debounce: return existing WI or create a new one after threshold."""
        count = await increment_debounce(component_id, settings.debounce_window_seconds)
        existing_id = await get_work_item_for_component(component_id)

        if existing_id:
            return existing_id

        if count >= settings.debounce_threshold:
            wi_id = await self._create_work_item(component_id, signals, count)
            await set_work_item_for_component(component_id, wi_id)
            return wi_id

        # Below threshold — use a temporary placeholder ID
        # (signals still stored, just not linked to a WI yet)
        return f"pending:{component_id}"

    async def _create_work_item(self, component_id: str, signals: list[dict], signal_count: int) -> str:
        """Create a new Work Item in PostgreSQL."""
        component_type = signals[0].get("component_type", "UNKNOWN")
        strategy = get_alert_strategy(component_id)
        alert_result = strategy.evaluate(component_id, signal_count, error_rate=1.0)

        wi_id = str(uuid.uuid4())
        async with get_session() as session:
            async with session.begin():
                wi = WorkItem(
                    id=wi_id,
                    component_id=component_id,
                    component_type=component_type,
                    status="OPEN",
                    priority=alert_result.priority.value,
                    alert_message=alert_result.message,
                    notify_teams=alert_result.notify_teams,
                    signal_count=signal_count,
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow(),
                )
                session.add(wi)

        self._work_items_created += 1
        logger.info(f"Work Item {wi_id} created for {component_id} [{alert_result.priority.value}]")
        return wi_id

    async def _persist_mongo_with_retry(self, signals: list[dict], retries: int = 3):
        """Insert signals into MongoDB with exponential backoff retry."""
        for attempt in range(retries):
            try:
                collection = get_signals_collection()
                await collection.insert_many(signals, ordered=False)
                return
            except Exception as e:
                if attempt == retries - 1:
                    logger.error(f"MongoDB persist failed after {retries} attempts: {e}")
                else:
                    wait = 2 ** attempt * 0.1
                    logger.warning(f"MongoDB persist attempt {attempt + 1} failed, retrying in {wait:.1f}s")
                    await asyncio.sleep(wait)

    async def _update_signal_counts(self, component_wi_map: dict, by_component: dict):
        """Bulk update signal_count on work items in PostgreSQL."""
        from sqlalchemy import update
        from app.models.orm import WorkItem as WIModel

        async with get_session() as session:
            async with session.begin():
                for component_id, signals in by_component.items():
                    wi_id = component_wi_map.get(component_id)
                    if wi_id and not wi_id.startswith("pending:"):
                        await session.execute(
                            update(WIModel)
                            .where(WIModel.id == wi_id)
                            .values(
                                signal_count=WIModel.signal_count + len(signals),
                                updated_at=datetime.utcnow(),
                            )
                        )

    def get_metrics(self) -> dict:
        now = time.monotonic()
        elapsed = now - self._window_start
        rate = self._window_count / elapsed if elapsed > 0 else 0

        # Reset window
        self._window_count = 0
        self._window_start = now

        return {
            "signals_per_sec": round(rate, 2),
            "queue_depth": self._queue.qsize(),
            "total_processed": self._total_processed,
            "work_items_created": self._work_items_created,
        }
