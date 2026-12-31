#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="${1:-/workspace/repo}"
git -C "${REPO_DIR}" apply --check "${SCRIPT_DIR}/reference.patch"
git -C "${REPO_DIR}" apply "${SCRIPT_DIR}/reference.patch"
echo "Applied reference.patch cleanly to ${REPO_DIR}"
