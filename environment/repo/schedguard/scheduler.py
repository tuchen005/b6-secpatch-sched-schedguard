"""Multi-tenant DAG workflow scheduler coordinating RBAC, validation, conditions & audit (locked)."""

from __future__ import annotations

from typing import Any

from schedguard.audit_log import AuditLogger
from schedguard.dag_validator import validate_dag
from schedguard.expr_eval import evaluate_condition
from schedguard.models import (
    DAGLimits,
    ExecutionSummary,
    Principal,
    WorkflowSpec,
)
from schedguard.rbac import authorize_action


class DAGScheduler:
    """Deterministic in-memory multi-tenant DAG workflow orchestrator."""

    def __init__(self, limits: DAGLimits | None = None) -> None:
        self.limits = limits or DAGLimits()
        self.workflows: dict[str, WorkflowSpec] = {}
        self.statuses: dict[str, str] = {}
        self.audit = AuditLogger()

    def submit_workflow(self, principal: Principal, spec: WorkflowSpec) -> tuple[str, ...]:
        """Authorize, validate, register, and audit a new workflow DAG."""
        authorize_action(principal, spec.tenant_id, "submit")
        order = validate_dag(spec.jobs, limits=self.limits)
        self.workflows[spec.workflow_id] = spec
        self.statuses[spec.workflow_id] = "submitted"
        self.audit.record(
            event="workflow_submitted",
            tenant_id=spec.tenant_id,
            user_id=principal.user_id,
            workflow_id=spec.workflow_id,
            payload={"metadata": spec.metadata, "job_count": len(spec.jobs)},
        )
        return order

    def run_workflow(
        self,
        principal: Principal,
        workflow_id: str,
        context: dict[str, Any] | None = None,
    ) -> ExecutionSummary:
        """Authorize and execute a registered workflow DAG using condition expressions."""
        spec = self.workflows[workflow_id]
        authorize_action(principal, spec.tenant_id, "run")
        order = validate_dag(spec.jobs, limits=self.limits)
        job_map = {job.job_id: job for job in spec.jobs}
        run_ctx = dict(context or {})
        executed: list[str] = []
        skipped: list[str] = []

        for job_id in order:
            job = job_map[job_id]
            should_run = evaluate_condition(job.condition, run_ctx)
            if should_run:
                executed.append(job_id)
                self.audit.record(
                    event="job_executed",
                    tenant_id=spec.tenant_id,
                    user_id=principal.user_id,
                    workflow_id=workflow_id,
                    payload={"job_id": job_id, "params": job.params},
                )
            else:
                skipped.append(job_id)

        self.statuses[workflow_id] = "completed"
        return ExecutionSummary(
            workflow_id=workflow_id,
            tenant_id=spec.tenant_id,
            executed_order=tuple(executed),
            skipped_jobs=tuple(skipped),
            status="completed",
        )

    def get_status(self, principal: Principal, workflow_id: str) -> str:
        """Authorize read permission and return the workflow status."""
        spec = self.workflows[workflow_id]
        authorize_action(principal, spec.tenant_id, "read")
        return self.statuses[workflow_id]

    def cancel_workflow(self, principal: Principal, workflow_id: str) -> str:
        """Authorize cancellation permission and mark workflow cancelled."""
        spec = self.workflows[workflow_id]
        authorize_action(principal, spec.tenant_id, "cancel")
        self.statuses[workflow_id] = "cancelled"
        self.audit.record(
            event="workflow_cancelled",
            tenant_id=spec.tenant_id,
            user_id=principal.user_id,
            workflow_id=workflow_id,
            payload={"reason": "user_requested"},
        )
        return "cancelled"
