"""Core immutable domain models and typed exceptions for SchedGuard (locked)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


class SchedGuardError(Exception):
    """Base exception for SchedGuard orchestrator validation and authorization errors."""


class UnsafeExpressionError(SchedGuardError):
    """Raised when a job condition expression uses disallowed syntax or identifiers."""


class AuthorizationError(SchedGuardError):
    """Raised when a principal lacks tenant ownership or role permission for an action."""


class DAGValidationError(SchedGuardError):
    """Raised when a workflow DAG contains cycles, missing references, or exceeds graph caps."""


@dataclass(frozen=True)
class Principal:
    """Authenticated caller identity with tenant namespace and assigned role."""

    user_id: str
    tenant_id: str
    role: str


@dataclass(frozen=True)
class JobSpec:
    """Declarative specification for one node inside a workflow DAG."""

    job_id: str
    depends_on: tuple[str, ...] = ()
    condition: str = "True"
    params: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class WorkflowSpec:
    """Multi-tenant DAG workflow definition."""

    workflow_id: str
    tenant_id: str
    jobs: tuple[JobSpec, ...]
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DAGLimits:
    """Deterministic structural caps guarding against malformed or unbounded DAG graphs."""

    max_nodes: int = 64
    max_edges: int = 128
    max_fanout: int = 16
    max_depth: int = 16


@dataclass(frozen=True)
class AuditRecord:
    """Structured audit log entry emitted on orchestrator lifecycle actions."""

    event: str
    tenant_id: str
    user_id: str
    workflow_id: str
    payload: dict[str, Any]


@dataclass(frozen=True)
class ExecutionSummary:
    """Result summary returned by DAGScheduler.run_workflow."""

    workflow_id: str
    tenant_id: str
    executed_order: tuple[str, ...]
    skipped_jobs: tuple[str, ...]
    status: str
