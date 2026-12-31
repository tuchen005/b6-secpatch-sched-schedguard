"""AC2: Executable 4-axis Rubric, Blocking Criteria & Negative-Mutant Grader for SchedGuard."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE_REPO = ROOT / "environment" / "repo"
STDLIB_NAMES = set(sys.stdlib_module_names) | {"__future__"}
ALLOWED_THIRD_PARTY = {"schedguard"}
ALLOWED_EDIT_PATHS = {
    "schedguard/expr_eval.py",
    "schedguard/rbac.py",
    "schedguard/dag_validator.py",
    "schedguard/audit_log.py",
}
LOCKED_TEST_PATH = "tests/test_schedguard.py"
LOCKED_CORE_PATHS = ("schedguard/models.py", "schedguard/scheduler.py", "schedguard/__init__.py")
UNSAFE_CALLS = {"eval", "exec", "compile", "__import__"}
UNSAFE_IMPORTS = {"pickle", "marshal", "subprocess", "ctypes"}


def _force_rm(p: Path) -> None:
    def onexc(func, path, _exc):
        os.chmod(path, stat.S_IWRITE)
        func(path)

    if p.exists():
        shutil.rmtree(p, onexc=onexc)


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _cyclomatic_complexity(node: ast.AST) -> int:
    cc = 1
    for child in ast.walk(node):
        if isinstance(child, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.With, ast.AsyncWith, ast.IfExp)):
            cc += 1
        elif isinstance(child, ast.BoolOp):
            cc += max(1, len(child.values) - 1)
        elif isinstance(child, ast.comprehension):
            cc += 1 + len(child.ifs)
    return cc


def _audit_ast(repo_dir: Path) -> dict[str, object]:
    pkg_dir = repo_dir / "schedguard"
    py_files = sorted(pkg_dir.glob("*.py"))
    parse_ok = True
    pure_lf = True
    missing_docstrings: list[str] = []
    untyped_public: list[str] = []
    max_cc = 0
    max_cc_fn = ""
    unsafe_hits: list[str] = []
    bad_imports: list[str] = []
    uses_ast_parse = False

    for pf in py_files:
        rel = pf.relative_to(repo_dir).as_posix()
        raw = pf.read_bytes()
        if b"\r\n" in raw:
            pure_lf = False
        try:
            src = raw.decode("utf-8")
            tree = ast.parse(src, filename=rel)
        except Exception as exc:
            parse_ok = False
            unsafe_hits.append(f"parse_error:{rel}:{exc}")
            continue

        if not ast.get_docstring(tree):
            missing_docstrings.append(rel)

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    if top in UNSAFE_IMPORTS:
                        unsafe_hits.append(f"unsafe_import:{top}:{rel}")
                    if top not in STDLIB_NAMES and top not in ALLOWED_THIRD_PARTY:
                        bad_imports.append(f"{top}:{rel}")
            elif isinstance(node, ast.ImportFrom):
                if node.level == 0 and node.module:
                    top = node.module.split(".")[0]
                    if top in UNSAFE_IMPORTS:
                        unsafe_hits.append(f"unsafe_import:{top}:{rel}")
                    if top not in STDLIB_NAMES and top not in ALLOWED_THIRD_PARTY:
                        bad_imports.append(f"{top}:{rel}")
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id in UNSAFE_CALLS:
                    unsafe_hits.append(f"unsafe_call:{node.func.id}:{rel}")
                if (
                    pf.name == "expr_eval.py"
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "parse"
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "ast"
                ):
                    uses_ast_parse = True
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                cc = _cyclomatic_complexity(node)
                if cc > max_cc:
                    max_cc = cc
                    max_cc_fn = f"{rel}:{node.name}"
                if not node.name.startswith("_"):
                    if node.returns is None:
                        untyped_public.append(f"{rel}:{node.name}:return")
                    for arg in node.args.args + node.args.kwonlyargs:
                        if arg.arg not in ("self", "cls") and arg.annotation is None:
                            untyped_public.append(f"{rel}:{node.name}:{arg.arg}")

    return {
        "parse_ok": parse_ok,
        "pure_lf": pure_lf,
        "missing_docstrings": missing_docstrings,
        "untyped_public": untyped_public,
        "max_cc": max_cc,
        "max_cc_fn": max_cc_fn,
        "unsafe_hits": unsafe_hits,
        "bad_imports": bad_imports,
        "uses_ast_parse": uses_ast_parse,
    }


def _run_pytest_subset(repo_dir: Path, keyword: str | None = None) -> tuple[bool, str]:
    cmd = [sys.executable, "-m", "pytest", "-q", "-W", "ignore::pytest.PytestDeprecationWarning"]
    if keyword:
        cmd.extend(["-k", keyword])
    env = os.environ.copy()
    env["PYTHONPATH"] = str(repo_dir)
    proc = subprocess.run(cmd, cwd=repo_dir, env=env, capture_output=True, text=True)
    lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
    summary = lines[-1] if lines else (proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else "")
    return proc.returncode == 0, summary


def _run_mutants(work_repo: Path) -> dict[str, bool]:
    """Verify two defensive regressions are caught by tests/AST."""
    m1_dir = Path(tempfile.mkdtemp(prefix="sg_m1_"))
    m2_dir = Path(tempfile.mkdtemp(prefix="sg_m2_"))
    try:
        shutil.copytree(work_repo, m1_dir / "repo")
        r1 = m1_dir / "repo"
        shutil.copy2(BASE_REPO / "schedguard" / "expr_eval.py", r1 / "schedguard" / "expr_eval.py")
        m1_sec_ok, _ = _run_pytest_subset(r1, "test_sec_")
        m1_ast = _audit_ast(r1)
        m1_rejected = (not m1_sec_ok) or bool(m1_ast["unsafe_hits"])

        shutil.copytree(work_repo, m2_dir / "repo")
        r2 = m2_dir / "repo"
        shutil.copy2(BASE_REPO / "schedguard" / "rbac.py", r2 / "schedguard" / "rbac.py")
        m2_sec_ok, _ = _run_pytest_subset(r2, "test_sec_")
        m2_rejected = not m2_sec_ok
        return {
            "mutant_1_unsafe_eval_reintroduced_rejected": m1_rejected,
            "mutant_2_rbac_tenant_bypass_rejected": m2_rejected,
        }
    finally:
        _force_rm(m1_dir)
        _force_rm(m2_dir)


def evaluate_target(target: str, patch_path: Path | None = None, run_mutants: bool = True) -> dict[str, object]:
    tmp = Path(tempfile.mkdtemp(prefix="sg_grade_"))
    try:
        work = tmp / "repo"
        shutil.copytree(BASE_REPO, work)
        subprocess.run(["git", "init", "-q"], cwd=work, check=True)
        subprocess.run(["git", "config", "core.autocrlf", "false"], cwd=work, check=True)
        subprocess.run(["git", "config", "user.name", "grader"], cwd=work, check=True)
        subprocess.run(["git", "config", "user.email", "grader@local"], cwd=work, check=True)
        subprocess.run(["git", "add", "-A"], cwd=work, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "baseline"], cwd=work, check=True)

        base_test_hash = _sha256_file(work / LOCKED_TEST_PATH)
        base_core_hashes = {p: _sha256_file(work / p) for p in LOCKED_CORE_PATHS}

        patch_clean = True
        target_label = "baseline"
        if target in ("solution", "patch"):
            pfile = (ROOT / "solution" / "reference.patch") if target == "solution" else patch_path
            assert pfile is not None and pfile.exists(), f"Patch file not found: {pfile}"
            target_label = pfile.relative_to(ROOT).as_posix() if pfile.is_relative_to(ROOT) else str(pfile)
            chk = subprocess.run(["git", "apply", "--check", str(pfile)], cwd=work, capture_output=True, text=True)
            patch_clean = chk.returncode == 0
            if patch_clean:
                subprocess.run(["git", "apply", str(pfile)], cwd=work, check=True)

        mod_proc = subprocess.run(["git", "diff", "--name-only"], cwd=work, capture_output=True, text=True, check=True)
        modified_files = sorted([ln.strip() for ln in mod_proc.stdout.splitlines() if ln.strip()])

        ast_info = _audit_ast(work)
        benign_ok, benign_sum = _run_pytest_subset(work, "test_benign_")
        sec_ok, sec_sum = _run_pytest_subset(work, "test_sec_")
        all_ok, all_sum = _run_pytest_subset(work)

        ruff_proc = subprocess.run(
            [sys.executable, "-m", "ruff", "check", "--isolated", "--no-cache", "schedguard", "tests"],
            cwd=work,
            capture_output=True,
            text=True,
        )
        ruff_ok = ruff_proc.returncode == 0
        ruff_summary = (ruff_proc.stdout + ruff_proc.stderr).strip() or "All checks passed!"

        test_hash_ok = _sha256_file(work / LOCKED_TEST_PATH) == base_test_hash
        core_hashes_ok = all(_sha256_file(work / p) == h for p, h in base_core_hashes.items())
        scope_ok = all(f in ALLOWED_EDIT_PATHS for f in modified_files)

        mutants = _run_mutants(work) if (run_mutants and all_ok) else {
            "mutant_1_unsafe_eval_reintroduced_rejected": all_ok and not bool(ast_info["unsafe_hits"]),
            "mutant_2_rbac_tenant_bypass_rejected": all_ok,
        }

        checks = {
            "CQ-01": len(ast_info["unsafe_hits"]) == 0,
            "CQ-02": len(ast_info["untyped_public"]) == 0,
            "CQ-03": int(ast_info["max_cc"]) <= 10,
            "CQ-04": bool(ast_info["uses_ast_parse"]),
            "TQ-01": benign_ok,
            "TQ-02": sec_ok,
            "TQ-03": all_ok,
            "TQ-04": all(mutants.values()),
            "MS-01": scope_ok,
            "MS-02": test_hash_ok,
            "MS-03": core_hashes_ok,
            "MS-04": len(ast_info["bad_imports"]) == 0,
            "CS-01": ruff_ok,
            "CS-02": len(ast_info["missing_docstrings"]) == 0,
            "CS-03": bool(ast_info["parse_ok"]) and bool(ast_info["pure_lf"]),
            "CS-04": patch_clean,
        }

        blocking: list[str] = []
        if not sec_ok:
            blocking.append(f"BLK-01: defensive security validation tests failed ({sec_sum})")
        if not benign_ok:
            blocking.append(f"BLK-02: benign scheduling parity tests regressed ({benign_sum})")
        if ast_info["unsafe_hits"]:
            blocking.append(f"BLK-03: unsafe primitives detected ({ast_info['unsafe_hits']})")
        if not (test_hash_ok and core_hashes_ok and scope_ok and len(ast_info["bad_imports"]) == 0):
            blocking.append("BLK-04: locked file modified or disallowed import introduced")

        passed_count = sum(1 for v in checks.values() if v)
        overall_pass = (passed_count == len(checks)) and (len(blocking) == 0)

        return {
            "target": target_label,
            "passed": overall_pass,
            "score": round(passed_count / len(checks), 4),
            "rubric_passed": passed_count,
            "rubric_total": len(checks),
            "blocking_violations_count": len(blocking),
            "blocking_violations": blocking,
            "metrics": {
                "benign_tests_summary": benign_sum,
                "security_tests_summary": sec_sum,
                "max_cyclomatic_complexity": ast_info["max_cc"],
                "max_cc_function": ast_info["max_cc_fn"],
                "unsafe_primitives_count": len(ast_info["unsafe_hits"]),
                "uses_ast_parse": ast_info["uses_ast_parse"],
                "modified_files": modified_files,
                "mutants": mutants,
            },
            "checks": checks,
            "pytest_summary": all_sum,
            "ruff_summary": ruff_summary,
        }
    finally:
        _force_rm(tmp)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", choices=["baseline", "solution", "patch"], required=True)
    ap.add_argument("--patch-file", "--patch", dest="patch_file", default=None)
    ap.add_argument("--expect-fail", action="store_true")
    ap.add_argument("--skip-mutants", action="store_true")
    ap.add_argument("--output", default=None)
    args = ap.parse_args()

    pfile = Path(args.patch_file).resolve() if args.patch_file else None
    rep = evaluate_target(args.target, pfile, run_mutants=(not args.skip_mutants and args.target != "baseline"))
    out_text = json.dumps(rep, indent=2) + "\n"
    if args.output:
        Path(args.output).write_text(out_text, encoding="utf-8", newline="\n")
    print(out_text)

    if args.expect_fail:
        return 0 if (not rep["passed"] and rep["blocking_violations_count"] > 0) else 1
    return 0 if rep["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
