"""
Unit tests for:
- RCA validation (mandatory fields, rejection without RCA)
- State machine transitions (valid and invalid)
- Alerting strategy selection
"""

import pytest
from datetime import datetime, timedelta

from app.core.state_machine import (
    validate_transition, WorkItemStatus,
    InvalidTransitionError, RCAIncompleteError,
    get_state,
)
from app.core.alerting import get_alert_strategy, Priority


# ─── State Machine Tests ───────────────────────────────────────────────────────

class TestStateMachineTransitions:

    def test_open_to_investigating_valid(self):
        new_status = validate_transition(WorkItemStatus.OPEN, WorkItemStatus.INVESTIGATING)
        assert new_status == WorkItemStatus.INVESTIGATING

    def test_investigating_to_resolved_valid(self):
        new_status = validate_transition(WorkItemStatus.INVESTIGATING, WorkItemStatus.RESOLVED)
        assert new_status == WorkItemStatus.RESOLVED

    def test_open_to_closed_invalid(self):
        with pytest.raises(InvalidTransitionError):
            validate_transition(WorkItemStatus.OPEN, WorkItemStatus.CLOSED)

    def test_open_to_resolved_invalid(self):
        with pytest.raises(InvalidTransitionError):
            validate_transition(WorkItemStatus.OPEN, WorkItemStatus.RESOLVED)

    def test_closed_is_terminal(self):
        # CLOSED has no allowed next states — any transition raises InvalidTransitionError
        with pytest.raises(InvalidTransitionError):
            validate_transition(WorkItemStatus.CLOSED, WorkItemStatus.OPEN)

    def test_investigating_can_go_back_to_open(self):
        new_status = validate_transition(WorkItemStatus.INVESTIGATING, WorkItemStatus.OPEN)
        assert new_status == WorkItemStatus.OPEN


# ─── RCA Validation Tests ──────────────────────────────────────────────────────

VALID_RCA = {
    "root_cause_category": "RESOURCE_EXHAUSTION",
    "fix_applied": "Increased Redis memory limit and added eviction policy.",
    "prevention_steps": "Add alerting at 70% memory threshold.",
    "start_time": datetime.utcnow().isoformat(),
    "end_time": (datetime.utcnow() + timedelta(hours=2)).isoformat(),
}


class TestRCAValidation:

    def test_close_with_valid_rca(self):
        new_status = validate_transition(WorkItemStatus.RESOLVED, WorkItemStatus.CLOSED, rca=VALID_RCA)
        assert new_status == WorkItemStatus.CLOSED

    def test_close_without_rca_raises(self):
        with pytest.raises(RCAIncompleteError):
            validate_transition(WorkItemStatus.RESOLVED, WorkItemStatus.CLOSED, rca=None)

    def test_close_with_empty_rca_raises(self):
        with pytest.raises(RCAIncompleteError):
            validate_transition(WorkItemStatus.RESOLVED, WorkItemStatus.CLOSED, rca={})

    def test_close_with_missing_fix_applied_raises(self):
        incomplete_rca = {**VALID_RCA, "fix_applied": ""}
        with pytest.raises(RCAIncompleteError) as exc:
            validate_transition(WorkItemStatus.RESOLVED, WorkItemStatus.CLOSED, rca=incomplete_rca)
        assert "fix_applied" in str(exc.value)

    def test_close_with_missing_prevention_steps_raises(self):
        incomplete_rca = {**VALID_RCA, "prevention_steps": ""}
        with pytest.raises(RCAIncompleteError) as exc:
            validate_transition(WorkItemStatus.RESOLVED, WorkItemStatus.CLOSED, rca=incomplete_rca)
        assert "prevention_steps" in str(exc.value)

    def test_close_with_missing_timestamps_raises(self):
        incomplete_rca = {**VALID_RCA, "start_time": None, "end_time": None}
        with pytest.raises(RCAIncompleteError):
            validate_transition(WorkItemStatus.RESOLVED, WorkItemStatus.CLOSED, rca=incomplete_rca)

    def test_non_closed_transition_ignores_rca(self):
        # RCA not required for non-CLOSED transitions
        new_status = validate_transition(WorkItemStatus.OPEN, WorkItemStatus.INVESTIGATING, rca=None)
        assert new_status == WorkItemStatus.INVESTIGATING


# ─── Alerting Strategy Tests ───────────────────────────────────────────────────

class TestAlertingStrategy:

    def test_rdbms_component_gets_p0(self):
        strategy = get_alert_strategy("RDBMS_PRIMARY_01")
        assert strategy.priority() == Priority.P0

    def test_db_prefix_gets_p0(self):
        strategy = get_alert_strategy("DB_REPLICA_02")
        assert strategy.priority() == Priority.P0

    def test_cache_component_gets_p2(self):
        strategy = get_alert_strategy("CACHE_CLUSTER_01")
        assert strategy.priority() == Priority.P2

    def test_api_component_gets_p1(self):
        strategy = get_alert_strategy("API_GATEWAY_PROD")
        assert strategy.priority() == Priority.P1

    def test_mcp_component_gets_p1(self):
        strategy = get_alert_strategy("MCP_HOST_EAST_01")
        assert strategy.priority() == Priority.P1

    def test_queue_component_gets_p1(self):
        strategy = get_alert_strategy("QUEUE_ORDERS_ASYNC")
        assert strategy.priority() == Priority.P1

    def test_unknown_component_gets_p3(self):
        strategy = get_alert_strategy("UNKNOWN_THING_XYZ")
        assert strategy.priority() == Priority.P3

    def test_alert_result_has_message(self):
        strategy = get_alert_strategy("RDBMS_MAIN")
        result = strategy.evaluate("RDBMS_MAIN", signal_count=150, error_rate=0.9)
        assert result.message
        assert "RDBMS_MAIN" in result.message
        assert result.notify_teams

    def test_cache_alert_result(self):
        strategy = get_alert_strategy("CACHE_CLUSTER_01")
        result = strategy.evaluate("CACHE_CLUSTER_01", signal_count=120, error_rate=0.5)
        assert result.priority == Priority.P2
        assert result.channel == "slack"
