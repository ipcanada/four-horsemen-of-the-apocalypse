#!/usr/bin/env bash
# Read-only. Print GPU power draw and the current limit. Never sets a cap.
set -euo pipefail

if ! command -v nvidia-smi >/dev/null 2>&1; then
  echo "nvidia-smi is not installed; nothing to report."
  exit 0
fi
echo "Read-only power query. This script does not change power limits."
nvidia-smi --query-gpu=index,name,power.draw,power.limit,power.max_limit --format=csv
