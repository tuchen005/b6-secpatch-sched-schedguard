"""Job condition evaluator for SchedGuard (baseline — uses dynamic eval)."""

from __future__ import annotations

from typing import Any


def evaluate_condition(expr: str, context: dict[str, Any]) -> bool:
    """Evaluate a condition expression against context (baseline uses unsafe eval)."""
    return bool(eval(expr, {}, dict(context)))
