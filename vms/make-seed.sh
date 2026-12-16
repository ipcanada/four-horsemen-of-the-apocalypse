#!/usr/bin/env bash
# Build the NoCloud seed ISO the orchestrator boots from.
# Without --apply, print the plan. Requires cloud-localds or xorriso for --apply.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
apply=0
src="$ROOT/vms/out"
out=""

usage() {
  echo "usage: make-seed.sh [--apply] [--dir RENDERED_DIR] [--out SEED.iso]"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply) apply=1 ;;
    --dir)
      src="$2"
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
      exit 2
      ;;
  esac
  shift
done

for file in user-data meta-data network-config; do
  if [[ ! -f "$src/$file" ]]; then
    echo "missing ${src}/${file}; run vms/render.py first" >&2
    exit 1
  fi
done

out="${out:-$src/orchestrator-seed.iso}"
if [[ "$apply" -eq 0 ]]; then
  echo "dry-run: would build ${out} from ${src}/{user-data,meta-data,network-config}"
  exit 0
fi

mkdir -p "$(dirname "$out")"
if command -v cloud-localds >/dev/null 2>&1; then
  cloud-localds --network-config "$src/network-config" "$out" "$src/user-data" "$src/meta-data"
elif command -v xorriso >/dev/null 2>&1; then
  stage="$(mktemp -d)"
  cp "$src/user-data" "$stage/user-data"
  cp "$src/meta-data" "$stage/meta-data"
  cp "$src/network-config" "$stage/network-config"
  xorriso -as mkisofs -output "$out" -volid cidata -joliet -rock "$stage"
  rm -rf "$stage"
else
  echo "need cloud-localds or xorriso" >&2
  exit 1
fi
echo "wrote ${out}"
