"""
Signal ingestion API routes.
"""

from fastapi import APIRouter, Request, HTTPException, Depends, status
from app.models.schemas import SignalPayload, BulkSignalPayload
from app.core.rate_limiter import get_rate_limiter

router = APIRouter()


def _get_processor(request: Request):
    from app.main import get_signal_processor
    proc = get_signal_processor()
    if not proc:
        raise HTTPException(status_code=503, detail="Signal processor not ready")
    return proc


@router.post("/", status_code=202)
async def ingest_signal(
    payload: SignalPayload,
    request: Request,
):
    """Ingest a single signal. Returns 202 Accepted immediately."""
    limiter = get_rate_limiter()
    client_ip = request.client.host if request.client else "unknown"

    if not await limiter.is_allowed(client_ip):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Slow down signal ingestion.",
        )

    processor = _get_processor(request)
    signal_dict = payload.model_dump(mode="json")
    accepted = await processor.enqueue(signal_dict)

    if not accepted:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="System under heavy load. Apply backpressure.",
        )

    return {"status": "accepted", "component_id": payload.component_id}


@router.post("/bulk", status_code=202)
async def ingest_signals_bulk(
    payload: BulkSignalPayload,
    request: Request,
):
    """Ingest up to 1000 signals in a single request."""
    limiter = get_rate_limiter()
    client_ip = request.client.host if request.client else "unknown"

    if not await limiter.consume(client_ip, tokens=len(payload.signals)):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded for batch of {len(payload.signals)} signals.",
        )

    processor = _get_processor(request)
    signals = [s.model_dump(mode="json") for s in payload.signals]
    accepted = await processor.enqueue_batch(signals)

    return {
        "status": "accepted",
        "submitted": len(signals),
        "accepted": accepted,
        "dropped": len(signals) - accepted,
    }


@router.get("/")
async def list_signals(
    component_id: str = None,
    work_item_id: str = None,
    limit: int = 100,
):
    """Query raw signals from MongoDB (data lake)."""
    from app.db.mongo import get_signals_collection

    collection = get_signals_collection()
    query = {}
    if component_id:
        query["component_id"] = component_id
    if work_item_id:
        query["work_item_id"] = work_item_id

    cursor = collection.find(query, {"_id": 0}).sort("timestamp", -1).limit(limit)
    signals = await cursor.to_list(length=limit)
    return {"signals": signals, "count": len(signals)}
