#!/usr/bin/env bash
# Left tmux pane: follow board.md and append typed lines to the inbox.
set -euo pipefail

if [[ -z "${RUN_DIR:-}" ]]; then
  echo "RUN_DIR is required" >&2
  exit 2
fi

board="$RUN_DIR/board.md"
inbox="$RUN_DIR/inbox"
touch "$board" "$inbox"
echo "Board updates stream below. A typed line is appended to the inbox. /stop ends the run."

tail -n +1 -F "$board" &
tail_pid=$!
cleanup() {
  kill "$tail_pid" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

if [[ ! -t 0 ]]; then
  wait "$tail_pid"
  exit 0
fi

while IFS= read -r line; do
  printf '%s\n' "$line" >>"$inbox"
done
