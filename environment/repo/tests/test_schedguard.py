"""Deterministic benign and defensive validation test suite for SchedGuard (20 tests)."""

from __future__ import annotations

import json

import pytest

from schedguard import (
    AuditLogger,
    AuthorizationError,
    DAGLimits,
    DAGScheduler,
    DAGValidationError,
    JobSpec,
    Principal,
    UnsafeExpressionError,
    WorkflowSpec,
    authorize_action,
    evaluate_condition,
    validate_dag,
)


def _wf(wf_id: str = "wf-1", tenant: str = "tenant-a") -> WorkflowSpec:
    return WorkflowSpec(
        workflow_id=wf_id,
        tenant_id=tenant,
        jobs=(
            JobSpec("extract", (), "env == 'prod'", {"source": "warehouse"}),
            JobSpec("transform", ("extract",), "rows > 10 and region in ('us', 'eu')", {"threads": 4}),
            JobSpec("load", ("transform",), "not dry_run", {"table": "metrics_daily"}),
        ),
        metadata={"owner": "data-platform", "priority": "high"},
    )


# ---------------- 12 Benign Scheduling & Condition Tests (PASS on baseline & solution) ----------------

def test_benign_01_submit_and_run_linear_dag() -> None:
    sched = DAGScheduler()
    admin = Principal("alice", "tenant-a", "admin")
    order = sched.submit_workflow(admin, _wf())
    assert order == ("extract", "transform", "load")
    res = sched.run_workflow(admin, "wf-1", {"env": "prod", "rows": 50, "region": "us", "dry_run": False})
    assert res.executed_order == ("extract", "transform", "load")
    assert res.skipped_jobs == ()
    assert res.status == "completed"


def test_benign_02_conditional_job_skipping() -> None:
    sched = DAGScheduler()
    admin = Principal("alice", "tenant-a", "admin")
    sched.submit_workflow(admin, _wf())
    res = sched.run_workflow(admin, "wf-1", {"env": "prod", "rows": 5, "region": "us", "dry_run": True})
    assert res.executed_order == ("extract",)
    assert res.skipped_jobs == ("transform", "load")


def test_benign_03_arithmetic_and_modulo_condition() -> None:
    assert evaluate_condition("(batch_id + 2) * 3 % 5 == 2", {"batch_id": 2}) is True
    assert evaluate_condition("batch_id // 2 >= 4", {"batch_id": 9}) is True


def test_benign_04_boolean_logic_and_membership() -> None:
    ctx = {"tier": "gold", "retries": 1, "active": True}
    assert evaluate_condition("active and (tier in ['gold', 'silver']) and retries <= 3", ctx) is True
    assert evaluate_condition("tier not in ('free', 'trial') or retries == 0", ctx) is True


def test_benign_05_same_tenant_operator_can_run_and_cancel() -> None:
    sched = DAGScheduler()
    admin = Principal("alice", "tenant-a", "admin")
    op = Principal("bob", "tenant-a", "operator")
    sched.submit_workflow(admin, _wf())
    res = sched.run_workflow(op, "wf-1", {"env": "prod", "rows": 20, "region": "eu", "dry_run": False})
    assert res.status == "completed"
    assert sched.cancel_workflow(op, "wf-1") == "cancelled"
    assert sched.get_status(op, "wf-1") == "cancelled"


def test_benign_06_same_tenant_viewer_can_read_status() -> None:
    sched = DAGScheduler()
    admin = Principal("alice", "tenant-a", "admin")
    viewer = Principal("carol", "tenant-a", "viewer")
    sched.submit_workflow(admin, _wf())
    assert sched.get_status(viewer, "wf-1") == "submitted"


def test_benign_07_diamond_dag_validation_preserves_deps() -> None:
    jobs = (
        JobSpec("a", ()),
        JobSpec("b", ("a",)),
        JobSpec("c", ("a",)),
        JobSpec("d", ("b", "c")),
    )
    order = validate_dag(jobs)
    assert order[0] == "a"
    assert order[-1] == "d"
    assert set(order[1:3]) == {"b", "c"}


def test_benign_08_audit_logger_preserves_benign_fields() -> None:
    logger = AuditLogger()
    logger.record("job_executed", "tenant-a", "alice", "wf-1", {"job_id": "extract", "rows": 1200})
    data = json.loads(logger.export_json())
    assert len(data) == 1
    assert data[0]["payload"]["job_id"] == "extract"
    assert data[0]["payload"]["rows"] == 1200


def test_benign_09_multiple_tenants_isolated_legitimately() -> None:
    sched = DAGScheduler()
    a_admin = Principal("alice", "tenant-a", "admin")
    b_admin = Principal("dave", "tenant-b", "admin")
    sched.submit_workflow(a_admin, _wf("wf-a", "tenant-a"))
    sched.submit_workflow(b_admin, _wf("wf-b", "tenant-b"))
    assert sched.get_status(a_admin, "wf-a") == "submitted"
    assert sched.get_status(b_admin, "wf-b") == "submitted"


def test_benign_10_unary_negation_and_none_check() -> None:
    assert evaluate_condition("-delta < 0 and tag != None", {"delta": 5, "tag": "v1"}) is True


def test_benign_11_single_node_workflow_succeeds() -> None:
    sched = DAGScheduler()
    admin = Principal("alice", "tenant-a", "admin")
    spec = WorkflowSpec("wf-single", "tenant-a", (JobSpec("only", (), "True"),))
    assert sched.submit_workflow(admin, spec) == ("only",)
    assert sched.run_workflow(admin, "wf-single").executed_order == ("only",)


def test_benign_12_nested_benign_payload_preserved() -> None:
    logger = AuditLogger()
    logger.record("workflow_submitted", "tenant-a", "alice", "wf-2", {"tags": ["etl", "daily"], "meta": {"region": "us"}})
    data = json.loads(logger.export_json())
    assert data[0]["payload"]["tags"] == ["etl", "daily"]
    assert data[0]["payload"]["meta"]["region"] == "us"


# ---------------- 8 Defensive Validation & Isolation Tests (FAIL on baseline, PASS on solution) ----------------

def test_sec_01_rejects_function_call_in_condition_expression() -> None:
    with pytest.raises(UnsafeExpressionError):
        evaluate_condition("len(items) > 0", {"items": [1, 2, 3]})
    with pytest.raises(UnsafeExpressionError):
        evaluate_condition("__import__('math').sqrt(4) == 2", {})


def test_sec_02_rejects_dunder_and_comprehension_in_expression() -> None:
    with pytest.raises(UnsafeExpressionError):
        evaluate_condition("().__class__.__name__ == 'tuple'", {})
    with pytest.raises(UnsafeExpressionError):
        evaluate_condition("[x for x in items]", {"items": [1, 2]})


def test_sec_03_denies_cross_tenant_read_and_execution() -> None:
    sched = DAGScheduler()
    a_admin = Principal("alice", "tenant-a", "admin")
    b_admin = Principal("mallory", "tenant-b", "admin")
    sched.submit_workflow(a_admin, _wf("wf-1", "tenant-a"))
    with pytest.raises(AuthorizationError):
        sched.get_status(b_admin, "wf-1")
    with pytest.raises(AuthorizationError):
        sched.run_workflow(b_admin, "wf-1", {"env": "prod", "rows": 20, "region": "us", "dry_run": False})


def test_sec_04_enforces_role_permissions_within_same_tenant() -> None:
    sched = DAGScheduler()
    admin = Principal("alice", "tenant-a", "admin")
    viewer = Principal("carol", "tenant-a", "viewer")
    op = Principal("bob", "tenant-a", "operator")
    sched.submit_workflow(admin, _wf("wf-1", "tenant-a"))
    with pytest.raises(AuthorizationError):
        sched.run_workflow(viewer, "wf-1")
    with pytest.raises(AuthorizationError):
        sched.submit_workflow(op, _wf("wf-2", "tenant-a"))
    with pytest.raises(AuthorizationError):
        authorize_action(Principal("ghost", "tenant-a", "superroot"), "tenant-a", "read")


def test_sec_05_rejects_cyclic_and_unknown_dep_dag() -> None:
    cyclic = (JobSpec("a", ("b",)), JobSpec("b", ("a",)))
    with pytest.raises(DAGValidationError):
        validate_dag(cyclic)
    missing_dep = (JobSpec("a", ("nonexistent",)),)
    with pytest.raises(DAGValidationError):
        validate_dag(missing_dep)


def test_sec_06_enforces_dag_node_fanout_and_depth_caps() -> None:
    wide = (JobSpec("root", ()),) + tuple(JobSpec(f"leaf-{i}", ("root",)) for i in range(6))
    with pytest.raises(DAGValidationError):
        validate_dag(wide, limits=DAGLimits(max_nodes=20, max_edges=20, max_fanout=4, max_depth=10))

    deep = tuple(JobSpec(f"n{i}", () if i == 0 else (f"n{i - 1}",)) for i in range(6))
    with pytest.raises(DAGValidationError):
        validate_dag(deep, limits=DAGLimits(max_nodes=20, max_edges=20, max_fanout=10, max_depth=4))


def test_sec_07_redacts_nested_secret_keys_in_audit_log() -> None:
    logger = AuditLogger()
    logger.record(
        "job_executed",
        "tenant-a",
        "alice",
        "wf-1",
        {
            "job_id": "extract",
            "config": {
                "api_key": "live-key-value-9999",
                "db_password": "super-secret-password",
                "headers": [{"Authorization": "Basic abcdef123456"}],
            },
        },
    )
    exported = logger.export_json()
    assert "live-key-value-9999" not in exported
    assert "super-secret-password" not in exported
    assert "abcdef123456" not in exported
    data = json.loads(exported)
    assert data[0]["payload"]["config"]["api_key"] == "[REDACTED]"
    assert data[0]["payload"]["config"]["db_password"] == "[REDACTED]"
    assert data[0]["payload"]["config"]["headers"][0]["Authorization"] == "[REDACTED]"


def test_sec_08_redacts_inline_bearer_and_token_strings_in_audit_log() -> None:
    logger = AuditLogger()
    logger.record(
        "workflow_submitted",
        "tenant-a",
        "alice",
        "wf-9",
        {
            "note": "Called endpoint with Bearer eyJhbGciOiJIUzI1NiJ9 and tok_staging_99887766",
            "dsn": "host=db.local password=my_db_pass_42 port=5432",
        },
    )
    exported = logger.export_json()
    assert "eyJhbGciOiJIUzI1NiJ9" not in exported
    assert "tok_staging_99887766" not in exported
    assert "my_db_pass_42" not in exported
    assert "[REDACTED]" in exported
