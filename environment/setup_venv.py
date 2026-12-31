"""Create an isolated local virtual environment for offline verification."""

from __future__ import annotations

import subprocess
import sys
import venv
from pathlib import Path

ENV_DIR = Path(__file__).resolve().parent
VENV_DIR = ENV_DIR / ".venv"


def main() -> int:
    if not VENV_DIR.exists():
        venv.create(VENV_DIR, with_pip=True)
    py = VENV_DIR / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    subprocess.run([str(py), "-m", "pip", "install", "-r", str(ENV_DIR / "requirements-lock.txt")], check=True)
    print(f"Venv ready: {VENV_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
