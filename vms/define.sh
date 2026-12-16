#!/usr/bin/env bash
# Render domains and, only with --apply, pass them to virsh define.
# Exits 2 while the inventory still has REPLACE_ME placeholders.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
apply=0
inv="$ROOT/vms/inventory.example.yaml"
out="$ROOT/vms/out"

usage() {
  echo "usage: define.sh [--apply] [--inventory FILE] [--out DIR]"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply) apply=1 ;;
    --inventory)
      inv="$2"
      shift
      ;;
    --out)
      out="$2"
      shift
      ;;
    -h | --help)
      usage
      exit 0
      ;;
    *)
      echo "unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
  shift
done

set +e
python3 "$ROOT/vms/render.py" --inventory "$inv" --out "$out"
rc=$?
set -e
if [[ "$rc" -eq 2 ]]; then
  echo "inventory still has REPLACE_ME placeholders; domains were rendered but not defined" >&2
  exit 2
fi
if [[ "$rc" -ne 0 ]]; then
  exit "$rc"
fi

if [[ "$apply" -eq 0 ]]; then
  echo "dry-run: rendered ${out}. Re-run with --apply to virsh define."
  exit 0
fi

if ! command -v virsh >/dev/null 2>&1; then
  echo "error: virsh is not installed" >&2
  exit 1
fi
shopt -s nullglob
for xml in "$out"/*.xml; do
  virsh define "$xml"
done
