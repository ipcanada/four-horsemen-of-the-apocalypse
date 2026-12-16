#!/usr/bin/env bash
# Stop llama-server processes this tree started. Without --apply, print only.
# A pid is signaled only when its command line contains llama-server.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
apply=0
run_dir="${RUN_DIR:-$ROOT/runs/baseline}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply) apply=1 ;;
    -h | --help)
      echo "usage: stop-llama-servers.sh [--apply]"
      exit 0
      ;;
    *)
      echo "unknown option: $1" >&2
      exit 2
      ;;
  esac
  shift
done

if [[ ! -d "$run_dir" ]]; then
  echo "no pid directory ${run_dir}"
  exit 0
fi

shopt -s nullglob
for pidfile in "$run_dir"/gpu*.pid; do
  pid="$(cat "$pidfile")"
  if [[ ! "$pid" =~ ^[0-9]+$ ]]; then
    echo "skip ${pidfile}: not a pid"
    continue
  fi
  cmd=""
  if [[ -r "/proc/${pid}/cmdline" ]]; then
    cmd="$(tr '\0' ' ' <"/proc/${pid}/cmdline")"
  fi
  if [[ "$cmd" != *llama-server* ]]; then
    echo "skip pid ${pid}: command line is not llama-server"
    continue
  fi
  if [[ "$apply" -eq 0 ]]; then
    echo "dry-run: would stop pid ${pid}"
    continue
  fi
  kill "$pid"
  echo "stopped pid ${pid}"
  rm -f "$pidfile"
done
