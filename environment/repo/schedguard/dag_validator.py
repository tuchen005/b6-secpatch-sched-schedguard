"""DAG validator for SchedGuard (baseline — omits cycle and size/fanout bounds)."""

from __future__ import annotations

from schedguard.models import DAGLimits, DAGValidationError, JobSpec


def validate_dag(jobs: tuple[JobSpec, ...], limits: DAGLimits | None = None) -> tuple[str, ...]:
    """Return job IDs in insertion order (baseline omits topological/cycle/limit enforcement)."""
    _ = limits
    if not jobs:
        raise DAGValidationError("Workflow must define at least one job")
    return tuple(job.job_id for job in jobs)
