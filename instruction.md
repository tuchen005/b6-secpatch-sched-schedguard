# SchedGuard — Hardening 4 Coupled DAG Orchestrator Isolation & Validation Flaws

## Task Overview
You are working on **SchedGuard**, a pure-Python multi-tenant DAG workflow orchestrator located in `schedguard/`.
Currently, all 12 benign workflow scheduling tests pass, while 8 defensive validation & isolation tests fail across four coupled boundaries.

## Required Hardening Changes
Modify **only** these four modules:
1. `schedguard/expr_eval.py`: Replace raw `eval(...)` with a strict `ast.parse(..., mode="eval")` whitelist evaluator supporting only boolean ops (`and`/`or`/`not`), comparisons (`==`, `!=`, `<`, `<=`, `>`, `>=`, `in`, `not in`), arithmetic (`+`, `-`, `*`, `//`, `%`, unary `+`/`-`), safe literals (`int`/`float`/`str`/`bool`/`None`/literal collections), context variable lookups, and public key attribute lookups on context dicts. Reject function calls, lambdas, comprehensions, `_`-prefixed/dunder names, and oversized expressions by raising `UnsafeExpressionError`.
2. `schedguard/rbac.py`: Enforce non-empty tenant IDs, exact tenant-namespace match (`principal.tenant_id == resource_tenant_id`), and strict role permission matrix (`viewer`: `read`; `operator`: `read`/`run`/`cancel`; `admin`: `read`/`submit`/`run`/`cancel`), raising `AuthorizationError` on cross-tenant or unauthorized actions.
3. `schedguard/dag_validator.py`: Implement Kahn's topological sort with deterministic tie-breaking, unknown/self-dependency rejection, cycle detection, and configurable `DAGLimits` (`max_nodes`, `max_edges`, `max_fanout`, `max_depth`), raising `DAGValidationError` on violations.
4. `schedguard/audit_log.py`: Recursively redact sensitive keys (`secret`, `token`, `password`, `passwd`, `api_key`, `apikey`, `private_key`, `authorization`, `credential`, case-insensitive substring match) across nested dicts/lists AND redact inline `Bearer <tok>`, `sk-...`, `tok_...`, and `password=...` strings with `"[REDACTED]"` while preserving benign audit metadata.

## Constraints
- Do NOT modify `tests/test_schedguard.py`, `schedguard/models.py`, `schedguard/scheduler.py`, or `schedguard/__init__.py`.
- Use only the Python standard library inside `schedguard/`.
- Keep all public functions fully type-annotated, every module documented with a docstring, `ruff check --isolated --no-cache` clean, and every function at cyclomatic complexity `<= 10`.
- Zero `eval`, `exec`, `compile`, `pickle`, or `subprocess` calls anywhere inside `schedguard/`.
