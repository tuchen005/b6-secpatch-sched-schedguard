#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python "${ROOT_DIR}/tests/check_package.py"
python "${ROOT_DIR}/tests/grade_rubric.py" --target baseline --expect-fail
python "${ROOT_DIR}/tests/grade_rubric.py" --target solution
python "${ROOT_DIR}/tests/verify_trial_artifact.py"
python "${ROOT_DIR}/tests/check_license.py"
