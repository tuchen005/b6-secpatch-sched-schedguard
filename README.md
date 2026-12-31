# SchedGuard (`b6-secpatch-sched-schedguard`)

Harbor-structured **B6 Security Patching · Workflow Orchestrator / Scheduler (Expert)** benchmark for ClawHunt Order `#22636` (`#13623`).

## What This Benchmark Tests
Hardening four coupled defensive boundaries in an original pure-Python multi-tenant DAG workflow orchestrator:
1. AST-whitelisted condition expression evaluator replacing `eval()` (`expr_eval.py`)
2. Multi-tenant namespace ownership & explicit role-permission RBAC (`rbac.py`)
3. Kahn cycle detection + deterministic node/edge/fan-out/depth DAG limits (`dag_validator.py`)
4. Recursive sensitive-key and inline token redaction in audit logs (`audit_log.py`)

## Quick Local Verification
```bash
python tests/check_package.py
python tests/grade_rubric.py --target baseline --expect-fail
python tests/grade_rubric.py --target solution
python tests/verify_trial_artifact.py
python tests/check_license.py
```
