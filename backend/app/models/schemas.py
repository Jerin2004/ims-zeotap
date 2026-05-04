"""
Pydantic models for request/response validation.
"""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field
from app.core.state_machine import WorkItemStatus
from app.core.alerting import Priority


# ─── Inbound Signal ───────────────────────────────────────────────────────────

class SignalPayload(BaseModel):
    component_id: str = Field(..., example="CACHE_CLUSTER_01")
    component_type: str = Field(..., example="CACHE")
    error_code: str = Field(..., example="CONNECTION_TIMEOUT")
    message: str = Field(..., example="Redis connection pool exhausted")
    severity: str = Field(default="ERROR", example="ERROR")
    metadata: dict = Field(default_factory=dict)
    timestamp: Optional[datetime] = Field(default_factory=datetime.utcnow)


class BulkSignalPayload(BaseModel):
    signals: list[SignalPayload] = Field(..., max_length=1000)


# ─── RCA ──────────────────────────────────────────────────────────────────────

class RCAPayload(BaseModel):
    root_cause_category: str = Field(..., example="RESOURCE_EXHAUSTION")
    fix_applied: str = Field(..., min_length=10, example="Increased Redis maxmemory and added eviction policy.")
    prevention_steps: str = Field(..., min_length=10, example="Add memory alerts at 70% threshold.")
    start_time: datetime
    end_time: datetime

    def as_dict(self) -> dict:
        return {
            "root_cause_category": self.root_cause_category,
            "fix_applied": self.fix_applied,
            "prevention_steps": self.prevention_steps,
            "start_time": self.start_time.isoformat(),
            "end_time": self.end_time.isoformat(),
        }


# ─── Work Item ────────────────────────────────────────────────────────────────

class WorkItemResponse(BaseModel):
    id: str
    component_id: str
    component_type: str
    status: WorkItemStatus
    priority: Priority
    alert_message: str
    signal_count: int
    mttr_seconds: Optional[float]
    rca: Optional[dict]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class TransitionRequest(BaseModel):
    status: WorkItemStatus
    rca: Optional[RCAPayload] = None


# ─── Dashboard ────────────────────────────────────────────────────────────────

class DashboardStats(BaseModel):
    total_open: int
    total_investigating: int
    total_resolved: int
    total_closed: int
    avg_mttr_seconds: Optional[float]
    signals_last_hour: int
