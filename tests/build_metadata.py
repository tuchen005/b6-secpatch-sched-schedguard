"""Generate metadata.json with SHA-256 checksums across all packaged deliverable files."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_PARTS = {".git", "__pycache__", ".pytest_cache", ".ruff_cache", ".venv"}


def main() -> int:
    files: dict[str, dict[str, object]] = {}
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file() or any(part in SKIP_PARTS for part in p.parts):
            continue
        rel = p.relative_to(ROOT).as_posix()
        if rel == "metadata.json":
            continue
        data = p.read_bytes()
        files[rel] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}

    meta = {
        "benchmark_id": "b6-secpatch-sched-schedguard",
        "order_ref": "#22636 (#13623)",
        "category": "B6 Security Patching · 编排调度器 · 专家",
        "license": "MIT",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "file_count": len(files),
        "files": files,
    }
    (ROOT / "metadata.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Wrote metadata.json ({len(files)} files indexed)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
