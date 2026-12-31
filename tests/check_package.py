"""AC1: Package structure, Harbor manifests, schema & patch cleanliness validator."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CORE_FILES = [
    "README.md",
    "instruction.md",
    "task.toml",
    "LICENSE",
    "PROVENANCE_AND_LICENSE.md",
    ".gitignore",
    "environment/Dockerfile",
    "environment/requirements-lock.txt",
    "environment/setup_venv.py",
    "environment/repo/schedguard/__init__.py",
    "environment/repo/schedguard/models.py",
    "environment/repo/schedguard/scheduler.py",
    "environment/repo/schedguard/expr_eval.py",
    "environment/repo/schedguard/rbac.py",
    "environment/repo/schedguard/dag_validator.py",
    "environment/repo/schedguard/audit_log.py",
    "environment/repo/tests/test_schedguard.py",
    "solution/solve.sh",
    "solution/reference.patch",
    "rubric/rubric.json",
    "rubric/blocking_criteria.json",
    "rubric/RUBRIC.md",
    "tests/test.sh",
    "tests/check_package.py",
    "tests/grade_rubric.py",
    "tests/verify_trial_artifact.py",
    "tests/check_license.py",
    "tests/build_metadata.py",
    "verification_report.json",
]

TRIAL_FILES = [
    "model_trials/prompt.md",
    "model_trials/model_patch.diff",
    "model_trials/raw_output.log",
    "model_trials/trial_grading_report.json",
    "metadata.json",
]


def _force_rm(p: Path) -> None:
    def onexc(func, path, _exc):
        os.chmod(path, stat.S_IWRITE)
        func(path)

    if p.exists():
        shutil.rmtree(p, onexc=onexc)


def fail(msg: str) -> None:
    print(f"[FAIL] {msg}", file=sys.stderr)
    raise SystemExit(1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-trials", action="store_true")
    args = ap.parse_args()

    req = CORE_FILES + ([] if args.skip_trials else TRIAL_FILES)
    missing = [f for f in req if not (ROOT / f).exists()]
    if missing:
        fail(f"Missing required files: {missing}")

    rubric = json.loads((ROOT / "rubric/rubric.json").read_text(encoding="utf-8"))
    blocking = json.loads((ROOT / "rubric/blocking_criteria.json").read_text(encoding="utf-8"))
    axes = sorted({c["axis"] for c in rubric.get("checks", [])})
    if axes != ["code_quality", "code_style", "modification_scope", "test_quality"] or len(rubric["checks"]) != 16:
        fail(f"Invalid rubric schema: axes={axes}, count={len(rubric.get('checks', []))}")
    if len(blocking.get("blocking_criteria", [])) != 4:
        fail("Expected 4 blocking criteria")

    patch_bytes = (ROOT / "solution/reference.patch").read_bytes()
    pure_lf = b"\r\n" not in patch_bytes
    if not pure_lf:
        fail("solution/reference.patch contains CRLF")

    tmp = Path(tempfile.mkdtemp(prefix="sg_chk_"))
    try:
        work = tmp / "repo"
        shutil.copytree(ROOT / "environment/repo", work)
        subprocess.run(["git", "init", "-q"], cwd=work, check=True)
        subprocess.run(["git", "config", "core.autocrlf", "false"], cwd=work, check=True)
        chk = subprocess.run(["git", "apply", "--check", str(ROOT / "solution/reference.patch")], cwd=work, capture_output=True, text=True)
        if chk.returncode != 0:
            fail(f"git apply --check failed: {chk.stderr}")
    finally:
        _force_rm(tmp)

    print(json.dumps({
        "check": "check_package",
        "status": "PASS",
        "required_files_verified": len(req),
        "rubric_axes": axes,
        "rubric_checks": len(rubric["checks"]),
        "blocking_criteria": len(blocking["blocking_criteria"]),
        "reference_patch_pure_lf": pure_lf,
        "reference_patch_apply_check": "PASS",
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
