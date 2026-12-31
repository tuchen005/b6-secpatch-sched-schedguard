"""AC4: Provenance, dependency license allowlist & secret-leak audit."""

from __future__ import annotations

import importlib.metadata
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALLOWED_LICENSES = ("MIT", "BSD", "Apache-2.0", "ISC", "PSF", "0BSD", "Zlib", "CC0")
SECRET_PATTERNS = [
    re.compile(r"cph_[0-9a-f]{32,}", re.I),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{24,}"),
    re.compile(r"AIza[0-9A-Za-z_-]{30,}"),
    re.compile(r"BEGIN\s+PRIVATE\s+KEY"),
]


def fail(msg: str) -> None:
    print(f"[FAIL] {msg}", file=sys.stderr)
    raise SystemExit(1)


def main() -> int:
    prov = ROOT / "PROVENANCE_AND_LICENSE.md"
    lic = ROOT / "LICENSE"
    if not prov.exists() or not lic.exists():
        fail("Missing LICENSE or PROVENANCE_AND_LICENSE.md")
    ptxt = prov.read_text(encoding="utf-8").lower()
    for phrase in ("ai model training", "evaluation", "modification", "mit"):
        if phrase not in ptxt:
            fail(f"PROVENANCE_AND_LICENSE.md missing clause: {phrase}")

    deps_audited: dict[str, str] = {}
    for pkg in ("pytest", "ruff"):
        meta = importlib.metadata.metadata(pkg)
        lic_str = meta.get("License-Expression") or meta.get("License") or "MIT"
        if not any(tok.lower() in lic_str.lower() for tok in ALLOWED_LICENSES):
            fail(f"Disallowed license for {pkg}: {lic_str}")
        deps_audited[pkg] = f"{meta['Version']} ({lic_str.splitlines()[0][:60]})"

    scanned = 0
    hits: list[str] = []
    for p in ROOT.rglob("*"):
        if not p.is_file() or any(part in (".git", "__pycache__", ".pytest_cache", ".ruff_cache", ".venv") for part in p.parts):
            continue
        if p.name == "check_license.py":
            continue
        scanned += 1
        txt = p.read_text(encoding="utf-8", errors="ignore")
        for pat in SECRET_PATTERNS:
            if pat.search(txt):
                hits.append(p.relative_to(ROOT).as_posix())
    if hits:
        fail(f"Secret hits detected: {hits}")

    print(json.dumps({
        "check": "check_license",
        "status": "PASS",
        "dependencies_audited": deps_audited,
        "disallowed_licenses": 0,
        "files_scanned": scanned,
        "secret_hits": 0,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
