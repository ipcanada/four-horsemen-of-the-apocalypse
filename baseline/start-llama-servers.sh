#!/usr/bin/env bash
# Start four llama-server processes, one GPU each, on 127.0.0.1:8081-8084.
# Does not change GPU power limits. Without --apply, print the commands.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
apply=0
listen="${LISTEN_HOST:-127.0.0.1}"
run_dir="${RUN_DIR:-$ROOT/runs/baseline}"

usage() {
  echo "usage: LISTEN_HOST=127.0.0.1 MODEL=... LLAMA_SERVER=... start-llama-servers.sh [--apply]"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply) apply=1 ;;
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

if [[ "$listen" == "0.0.0.0" || "$listen" == "::" || "$listen" == "*" ]]; then
  echo "refusing to listen on all interfaces (${listen})" >&2
  exit 2
fi

model="${MODEL:-/path/to/model.gguf}"
server="${LLAMA_SERVER:-llama-server}"
if [[ "$apply" -eq 1 ]]; then
  if [[ -z "${MODEL:-}" || -z "${LLAMA_SERVER:-}" ]]; then
    echo "MODEL and LLAMA_SERVER are required with --apply" >&2
    exit 2
  fi
  mkdir -p "$run_dir"
fi

for index in 0 1 2 3; do
  port="$((8081 + index))"
  echo "CUDA_VISIBLE_DEVICES=${index} ${server} -m ${model} --host ${listen} --port ${port} -ngl 99 --alias qwen4-35b-a3b"
  if [[ "$apply" -eq 0 ]]; then
    continue
  fi
  pidfile="$run_dir/gpu${index}.pid"
  if [[ -f "$pidfile" ]]; then
    old="$(cat "$pidfile")"
    if [[ "$old" =~ ^[0-9]+$ ]] && kill -0 "$old" 2>/dev/null; then
      echo "already running: gpu${index} pid ${old}"
      continue
    fi
  fi
  # API_KEY is optional. It is visible in the process list when set.
  args=(-m "$MODEL" --host "$listen" --port "$port" -ngl 99 --alias qwen4-35b-a3b)
  if [[ -n "${API_KEY:-}" ]]; then
    args+=(--api-key "$API_KEY")
  fi
  CUDA_VISIBLE_DEVICES="$index" "$LLAMA_SERVER" "${args[@]}" >"$run_dir/gpu${index}.log" 2>&1 &
  echo $! >"$pidfile"
  echo "started gpu${index} pid $(cat "$pidfile")"
done

if [[ "$apply" -eq 0 ]]; then
  echo "dry-run: no servers started and no power limit was changed"
fi
