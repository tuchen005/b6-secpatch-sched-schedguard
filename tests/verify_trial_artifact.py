"""AC3: Independently re-apply and verify the blind frontier-model trial artifact."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from grade_rubric import evaluate_target


def fail(msg: str) -> None:
    print(f"[FAIL] {msg}", file=sys.stderr)
    raise SystemExit(1)


def main() -> int:
    trial_dir = ROOT / "model_trials"
    for name in ("prompt.md", "model_patch.diff", "raw_output.log", "trial_grading_report.json"):
        p = trial_dir / name
        if not p.exists() or p.stat().st_size == 0:
            fail(f"Missing or empty trial artifact: {p.relative_to(ROOT)}")

    recorded = json.loads((trial_dir / "trial_grading_report.json").read_text(encoding="utf-8"))
    reproduced = evaluate_target("patch", trial_dir / "model_patch.diff", run_mutants=False)

    mismatches = [
        {"check": k, "recorded": v, "reproduced": reproduced["checks"].get(k)}
        for k, v in recorded.get("checks", {}).items()
        if reproduced["checks"].get(k) != v
    ]
    if mismatches or reproduced["passed"] != recorded.get("passed"):
        fail(f"Trial artifact verification mismatch: {mismatches}")

    print(json.dumps({
        "check": "verify_trial_artifact",
        "status": "PASS",
        "model_id": recorded.get("model_id"),
        "trial_passed": reproduced["passed"],
        "recorded_score": recorded.get("score"),
        "reproduced_score": reproduced["score"],
        "reproduced_pytest": reproduced["pytest_summary"],
        "reproduced_blocking_violations": reproduced["blocking_violations_count"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
