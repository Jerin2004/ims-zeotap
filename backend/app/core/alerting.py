"""
Alerting Strategy Pattern.
Each component type maps to a priority strategy that determines
how incidents are classified and who gets notified.
"""

from abc import ABC, abstractmethod
from enum import Enum
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)


class Priority(str, Enum):
    P0 = "P0"   # Critical - immediate page
    P1 = "P1"   # High - notify on-call
    P2 = "P2"   # Medium - ticket only
    P3 = "P3"   # Low - log only


@dataclass
class AlertResult:
    priority: Priority
    channel: str
    message: str
    notify_teams: list[str]


class AlertStrategy(ABC):
    """Abstract base for all alerting strategies."""

    @abstractmethod
    def evaluate(self, component_id: str, signal_count: int, error_rate: float) -> AlertResult:
        ...

    @abstractmethod
    def priority(self) -> Priority:
        ...


class RDBMSAlertStrategy(AlertStrategy):
    """P0 - Database failures are critical."""

    def priority(self) -> Priority:
        return Priority.P0

    def evaluate(self, component_id: str, signal_count: int, error_rate: float) -> AlertResult:
        logger.warning(f"[P0 ALERT] RDBMS failure detected on {component_id}")
        return AlertResult(
            priority=Priority.P0,
            channel="pagerduty",
            message=f"CRITICAL: RDBMS {component_id} failure. {signal_count} signals in window. Error rate: {error_rate:.1%}",
            notify_teams=["dba-team", "sre-oncall", "engineering-leads"],
        )


class APIAlertStrategy(AlertStrategy):
    """P1 - API failures are high severity."""

    def priority(self) -> Priority:
        return Priority.P1

    def evaluate(self, component_id: str, signal_count: int, error_rate: float) -> AlertResult:
        logger.warning(f"[P1 ALERT] API failure detected on {component_id}")
        return AlertResult(
            priority=Priority.P1,
            channel="slack",
            message=f"HIGH: API {component_id} degraded. {signal_count} signals. Error rate: {error_rate:.1%}",
            notify_teams=["backend-team", "sre-oncall"],
        )


class CacheAlertStrategy(AlertStrategy):
    """P2 - Cache failures are medium severity."""

    def priority(self) -> Priority:
        return Priority.P2

    def evaluate(self, component_id: str, signal_count: int, error_rate: float) -> AlertResult:
        logger.info(f"[P2 ALERT] Cache failure detected on {component_id}")
        return AlertResult(
            priority=Priority.P2,
            channel="slack",
            message=f"MEDIUM: Cache {component_id} miss spike. {signal_count} signals.",
            notify_teams=["platform-team"],
        )


class QueueAlertStrategy(AlertStrategy):
    """P1 - Queue failures can cause cascading issues."""

    def priority(self) -> Priority:
        return Priority.P1

    def evaluate(self, component_id: str, signal_count: int, error_rate: float) -> AlertResult:
        logger.warning(f"[P1 ALERT] Async queue failure on {component_id}")
        return AlertResult(
            priority=Priority.P1,
            channel="slack",
            message=f"HIGH: Queue {component_id} backlog/failure. {signal_count} signals.",
            notify_teams=["messaging-team", "sre-oncall"],
        )


class MCPAlertStrategy(AlertStrategy):
    """P1 - MCP host failures."""

    def priority(self) -> Priority:
        return Priority.P1

    def evaluate(self, component_id: str, signal_count: int, error_rate: float) -> AlertResult:
        logger.warning(f"[P1 ALERT] MCP Host failure on {component_id}")
        return AlertResult(
            priority=Priority.P1,
            channel="pagerduty",
            message=f"HIGH: MCP Host {component_id} unresponsive. {signal_count} signals.",
            notify_teams=["infra-team", "sre-oncall"],
        )


class NoSQLAlertStrategy(AlertStrategy):
    """P2 - NoSQL store issues."""

    def priority(self) -> Priority:
        return Priority.P2

    def evaluate(self, component_id: str, signal_count: int, error_rate: float) -> AlertResult:
        return AlertResult(
            priority=Priority.P2,
            channel="slack",
            message=f"MEDIUM: NoSQL {component_id} degraded. {signal_count} signals.",
            notify_teams=["data-team"],
        )


class DefaultAlertStrategy(AlertStrategy):
    """P3 - Fallback for unknown component types."""

    def priority(self) -> Priority:
        return Priority.P3

    def evaluate(self, component_id: str, signal_count: int, error_rate: float) -> AlertResult:
        return AlertResult(
            priority=Priority.P3,
            channel="log",
            message=f"LOW: Unknown component {component_id}. {signal_count} signals.",
            notify_teams=[],
        )


# Strategy registry - maps component_type prefix to strategy
STRATEGY_REGISTRY: dict[str, AlertStrategy] = {
    "RDBMS": RDBMSAlertStrategy(),
    "DB": RDBMSAlertStrategy(),
    "API": APIAlertStrategy(),
    "CACHE": CacheAlertStrategy(),
    "QUEUE": QueueAlertStrategy(),
    "MCP": MCPAlertStrategy(),
    "NOSQL": NoSQLAlertStrategy(),
}

_default_strategy = DefaultAlertStrategy()


def get_alert_strategy(component_id: str) -> AlertStrategy:
    """Resolve the correct strategy by matching component_id prefix."""
    component_upper = component_id.upper()
    for prefix, strategy in STRATEGY_REGISTRY.items():
        if component_upper.startswith(prefix):
            return strategy
    return _default_strategy
