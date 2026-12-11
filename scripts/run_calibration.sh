#!/usr/bin/env bash
set -euo pipefail
project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_dir"
if [[ ! -x .venv/bin/python ]]; then
  echo 'Create the project environment first; see docs/guides/calibration.md.' >&2
  exit 1
fi
exec .venv/bin/python -m naturepath.calibration "$@"
