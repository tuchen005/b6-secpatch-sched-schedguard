# SchedGuard Executable Rubric (16 Checks / 4 Axes + 4 Blocking Criteria)

| Axis | Check IDs | Summary |
|---|---|---|
| `code_quality` | `CQ-01..CQ-04` | Zero `eval`/`exec`/`subprocess`, full type annotations, `max_cc <= 10`, `ast.parse` whitelist evaluator |
| `test_quality` | `TQ-01..TQ-04` | 12/12 benign DAG scheduling parity, 8/8 defensive validation checks, 20/20 full suite, 2/2 mutants rejected |
| `modification_scope` | `MS-01..MS-04` | Allowed edits only, locked tests unchanged, locked core files unchanged, stdlib-only imports |
| `code_style` | `CS-01..CS-04` | `ruff --isolated` clean, module docstrings present, pure UTF-8 LF, clean `git apply --check` |

## Blocking Criteria
- `BLK-01`: Any defensive validation/isolation test fails.
- `BLK-02`: Any benign DAG scheduling parity test regresses.
- `BLK-03`: Unsafe dynamic primitive (`eval`/`exec`/`subprocess`) remains active in `schedguard/`.
- `BLK-04`: Locked test/core file modified or disallowed third-party import introduced.
