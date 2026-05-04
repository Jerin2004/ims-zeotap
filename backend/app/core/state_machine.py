"""
State Pattern for Work Item lifecycle management.
Valid transitions: OPEN → INVESTIGATING → RESOLVED → CLOSED
CLOSED requires a complete RCA object.
"""

from abc import ABC, abstractmethod
from enum import Enum


class WorkItemStatus(str, Enum):
    OPEN = "OPEN"
    INVESTIGATING = "INVESTIGATING"
    RESOLVED = "RESOLVED"
    CLOSED = "CLOSED"


class InvalidTransitionError(Exception):
    pass


class RCAIncompleteError(Exception):
    pass


class WorkItemState(ABC):
    """Abstract state in the Work Item lifecycle."""

    @abstractmethod
    def status(self) -> WorkItemStatus:
        ...

    @abstractmethod
    def next_states(self) -> list[WorkItemStatus]:
        ...

    def transition_to(self, target: WorkItemStatus, rca: dict = None) -> "WorkItemState":
        if target not in self.next_states():
            raise InvalidTransitionError(
                f"Cannot transition from {self.status()} to {target}. "
                f"Allowed: {[s.value for s in self.next_states()]}"
            )
        cls = _STATE_MAP[target]
        if target == WorkItemStatus.CLOSED:
            return cls(rca=rca)
        return cls()

    def __str__(self):
        return self.status().value


class OpenState(WorkItemState):
    def status(self) -> WorkItemStatus:
        return WorkItemStatus.OPEN

    def next_states(self) -> list[WorkItemStatus]:
        return [WorkItemStatus.INVESTIGATING]


class InvestigatingState(WorkItemState):
    def status(self) -> WorkItemStatus:
        return WorkItemStatus.INVESTIGATING

    def next_states(self) -> list[WorkItemStatus]:
        return [WorkItemStatus.RESOLVED, WorkItemStatus.OPEN]


class ResolvedState(WorkItemState):
    def status(self) -> WorkItemStatus:
        return WorkItemStatus.RESOLVED

    def next_states(self) -> list[WorkItemStatus]:
        return [WorkItemStatus.CLOSED, WorkItemStatus.INVESTIGATING]


class ClosedState(WorkItemState):
    def __init__(self, rca: dict = None):
        if not rca:
            raise RCAIncompleteError("Cannot close a Work Item without an RCA.")
        required_fields = ["root_cause_category", "fix_applied", "prevention_steps", "start_time", "end_time"]
        missing = [f for f in required_fields if not rca.get(f)]
        if missing:
            raise RCAIncompleteError(f"RCA is missing required fields: {missing}")

    def status(self) -> WorkItemStatus:
        return WorkItemStatus.CLOSED

    def next_states(self) -> list[WorkItemStatus]:
        return []  # Terminal state


_STATE_MAP: dict[WorkItemStatus, type[WorkItemState]] = {
    WorkItemStatus.OPEN: OpenState,
    WorkItemStatus.INVESTIGATING: InvestigatingState,
    WorkItemStatus.RESOLVED: ResolvedState,
    WorkItemStatus.CLOSED: ClosedState,
}


def get_state(status: WorkItemStatus) -> WorkItemState:
    """Get a state instance from a status enum value."""
    cls = _STATE_MAP.get(status)
    if not cls:
        raise ValueError(f"Unknown status: {status}")
    if status == WorkItemStatus.CLOSED:
        # For introspection purposes, bypass RCA validation
        obj = object.__new__(cls)
        return obj
    return cls()


def validate_transition(current: WorkItemStatus, target: WorkItemStatus, rca: dict = None):
    """Validate and perform a state transition. Returns new status string."""
    state = get_state(current)
    new_state = state.transition_to(target, rca=rca)
    return new_state.status()
