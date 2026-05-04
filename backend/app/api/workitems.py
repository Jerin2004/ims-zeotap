"""
Work Items API routes - CRUD, state transitions, RCA, MTTR.
"""

from datetime import datetime
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, update

from app.db.postgres import get_db
from app.db.redis_client import cache_dashboard, get_cached_dashboard, clear_work_item_for_component
from app.models.orm import WorkItem
from app.models.schemas import TransitionRequest, DashboardStats, WorkItemResponse
from app.core.state_machine import (
    validate_transition, WorkItemStatus,
    InvalidTransitionError, RCAIncompleteError
)

router = APIRouter()


@router.get("/", response_model=list[dict])
async def list_work_items(
    status: str = None,
    priority: str = None,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
):
    """List work items filtered by status/priority, sorted by priority then created_at."""
    q = select(WorkItem).order_by(WorkItem.priority, WorkItem.created_at.desc()).limit(limit)
    if status:
        q = q.where(WorkItem.status == status.upper())
    if priority:
        q = q.where(WorkItem.priority == priority.upper())

    result = await db.execute(q)
    items = result.scalars().all()
    return [wi.to_dict() for wi in items]


@router.get("/dashboard", response_model=dict)
async def dashboard_stats(db: AsyncSession = Depends(get_db)):
    """Return dashboard state. Served from Redis cache when fresh."""
    cached = await get_cached_dashboard()
    if cached:
        return cached

    # Compute from PostgreSQL
    counts = await db.execute(
        select(WorkItem.status, func.count(WorkItem.id))
        .group_by(WorkItem.status)
    )
    status_map = {row[0]: row[1] for row in counts}

    mttr_result = await db.execute(
        select(func.avg(WorkItem.mttr_seconds)).where(WorkItem.mttr_seconds.isnot(None))
    )
    avg_mttr = mttr_result.scalar()

    data = {
        "total_open": status_map.get("OPEN", 0),
        "total_investigating": status_map.get("INVESTIGATING", 0),
        "total_resolved": status_map.get("RESOLVED", 0),
        "total_closed": status_map.get("CLOSED", 0),
        "avg_mttr_seconds": round(avg_mttr, 2) if avg_mttr else None,
        "refreshed_at": datetime.utcnow().isoformat(),
    }

    await cache_dashboard(data)
    return data


@router.get("/{work_item_id}", response_model=dict)
async def get_work_item(work_item_id: str, db: AsyncSession = Depends(get_db)):
    wi = await db.get(WorkItem, work_item_id)
    if not wi:
        raise HTTPException(status_code=404, detail="Work item not found")
    return wi.to_dict()


@router.patch("/{work_item_id}/transition", response_model=dict)
async def transition_work_item(
    work_item_id: str,
    body: TransitionRequest,
    db: AsyncSession = Depends(get_db),
):
    """Transition a work item to a new status. Enforces State Pattern rules."""
    async with db.begin():
        wi = await db.get(WorkItem, work_item_id, with_for_update=True)
        if not wi:
            raise HTTPException(status_code=404, detail="Work item not found")

        current = WorkItemStatus(wi.status)
        target = body.status
        rca_dict = body.rca.as_dict() if body.rca else None

        try:
            new_status = validate_transition(current, target, rca=rca_dict)
        except InvalidTransitionError as e:
            raise HTTPException(status_code=422, detail=str(e))
        except RCAIncompleteError as e:
            raise HTTPException(status_code=422, detail=f"RCA incomplete: {e}")

        # Calculate MTTR when closing
        mttr = None
        if new_status == WorkItemStatus.CLOSED and rca_dict:
            start = datetime.fromisoformat(rca_dict["start_time"])
            end = datetime.fromisoformat(rca_dict["end_time"])
            mttr = (end - start).total_seconds()

        await db.execute(
            update(WorkItem)
            .where(WorkItem.id == work_item_id)
            .values(
                status=new_status.value,
                rca=rca_dict,
                mttr_seconds=mttr,
                updated_at=datetime.utcnow(),
            )
        )

        # Clear Redis debounce for this component on CLOSED
        if new_status == WorkItemStatus.CLOSED:
            await clear_work_item_for_component(wi.component_id)

    await db.refresh(wi)
    return {**wi.to_dict(), "status": new_status.value, "mttr_seconds": mttr}


@router.get("/{work_item_id}/signals")
async def get_work_item_signals(work_item_id: str, limit: int = 200):
    """Get raw signals linked to this Work Item from MongoDB."""
    from app.db.mongo import get_signals_collection
    collection = get_signals_collection()
    cursor = collection.find(
        {"work_item_id": work_item_id}, {"_id": 0}
    ).sort("timestamp", -1).limit(limit)
    signals = await cursor.to_list(length=limit)
    return {"signals": signals, "count": len(signals)}
