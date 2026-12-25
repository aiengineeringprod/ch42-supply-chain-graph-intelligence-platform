"""Explicit, validated state machines for workflow runs and mitigation proposals (PRD section 8)."""
from __future__ import annotations

from enum import StrEnum


class WorkflowStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    AWAITING_REVIEW = "awaiting_review"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed_out"


WORKFLOW_TRANSITIONS: dict[WorkflowStatus, frozenset[WorkflowStatus]] = {
    WorkflowStatus.QUEUED: frozenset({WorkflowStatus.RUNNING, WorkflowStatus.CANCELLED}),
    WorkflowStatus.RUNNING: frozenset({
        WorkflowStatus.AWAITING_REVIEW, WorkflowStatus.COMPLETED, WorkflowStatus.FAILED,
        WorkflowStatus.CANCELLED, WorkflowStatus.TIMED_OUT,
    }),
    WorkflowStatus.AWAITING_REVIEW: frozenset({WorkflowStatus.COMPLETED, WorkflowStatus.CANCELLED}),
    WorkflowStatus.COMPLETED: frozenset(),
    WorkflowStatus.FAILED: frozenset(),
    WorkflowStatus.CANCELLED: frozenset(),
    WorkflowStatus.TIMED_OUT: frozenset(),
}


class MitigationStatus(StrEnum):
    PROPOSED = "proposed"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXECUTING = "executing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    UNKNOWN_OUTCOME = "unknown_outcome"


MITIGATION_TRANSITIONS: dict[MitigationStatus, frozenset[MitigationStatus]] = {
    MitigationStatus.PROPOSED: frozenset({MitigationStatus.APPROVED, MitigationStatus.REJECTED}),
    MitigationStatus.APPROVED: frozenset({MitigationStatus.EXECUTING}),
    MitigationStatus.REJECTED: frozenset(),
    MitigationStatus.EXECUTING: frozenset({MitigationStatus.SUCCEEDED, MitigationStatus.FAILED, MitigationStatus.UNKNOWN_OUTCOME}),
    MitigationStatus.SUCCEEDED: frozenset(),
    MitigationStatus.FAILED: frozenset(),
    # Unknown outcome is resolved only by reconciliation, never by blind retry.
    MitigationStatus.UNKNOWN_OUTCOME: frozenset({MitigationStatus.SUCCEEDED, MitigationStatus.FAILED}),
}


class InvalidTransition(ValueError):
    pass


def ensure_workflow_transition(current: WorkflowStatus, target: WorkflowStatus) -> None:
    if target not in WORKFLOW_TRANSITIONS[current]:
        raise InvalidTransition(f"workflow cannot move {current} -> {target}")


def ensure_mitigation_transition(current: MitigationStatus, target: MitigationStatus) -> None:
    if target not in MITIGATION_TRANSITIONS[MitigationStatus(current)]:
        raise InvalidTransition(f"mitigation cannot move {current} -> {target}")
