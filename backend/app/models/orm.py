"""
SQLAlchemy async models for PostgreSQL (Source of Truth).
"""

from datetime import datetime
import uuid
from sqlalchemy import Column, String, Integer, Float, DateTime, JSON, Text, func
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class WorkItem(Base):
    __tablename__ = "work_items"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    component_id = Column(String, nullable=False, index=True)
    component_type = Column(String, nullable=False)
    status = Column(String, nullable=False, default="OPEN")
    priority = Column(String, nullable=False, default="P3")
    alert_message = Column(Text, nullable=False, default="")
    notify_teams = Column(JSON, nullable=False, default=list)
    signal_count = Column(Integer, nullable=False, default=1)
    mttr_seconds = Column(Float, nullable=True)
    rca = Column(JSON, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "component_id": self.component_id,
            "component_type": self.component_type,
            "status": self.status,
            "priority": self.priority,
            "alert_message": self.alert_message,
            "signal_count": self.signal_count,
            "mttr_seconds": self.mttr_seconds,
            "rca": self.rca,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
