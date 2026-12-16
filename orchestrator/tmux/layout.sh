#!/usr/bin/env bash
# Five panes: board + input on the left, four agent streams stacked on the right.
set -euo pipefail

print_only=0
session="${SESSION:-horsemen}"
run_dir=""

usage() {
  echo "usage: layout.sh [--print] [--session NAME] RUN_DIR"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --print) print_only=1 ;;
    --session)
      session="$2"
      shift
      ;;
    -h | --help)
      usage
      exit 0
      ;;
    *) run_dir="$1" ;;
  esac
  shift
done

if [[ -z "$run_dir" ]]; then
  usage >&2
  exit 2
fi

mkdir -p "$run_dir/streams"
touch "$run_dir/board.md" "$run_dir/inbox"
for name in gpu0 gpu1 gpu2 gpu3; do
  touch "$run_dir/streams/${name}.log"
done

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
board_cmd="RUN_DIR=$(printf '%q' "$run_dir") bash $(printf '%q' "$here/board-pane.sh")"

if [[ "$print_only" -eq 1 ]]; then
  printf 'session: %s\n' "$session"
  printf 'pane0: %s\n' "$board_cmd"
  for name in gpu0 gpu1 gpu2 gpu3; do
    printf 'pane: tail -n +1 -F %s\n' "$run_dir/streams/${name}.log"
  done
  printf 'layout: main-vertical\n'
  exit 0
fi

if ! command -v tmux >/dev/null 2>&1; then
  echo "tmux is not installed" >&2
  exit 1
fi
if tmux has-session -t "$session" 2>/dev/null; then
  echo "session ${session} already exists"
  exit 0
fi

tmux new-session -d -s "$session" -n agents "$board_cmd"
tmux split-window -h -t "${session}:0" "tail -n +1 -F $(printf '%q' "$run_dir/streams/gpu0.log")"
tmux split-window -v -t "${session}:0.1" "tail -n +1 -F $(printf '%q' "$run_dir/streams/gpu1.log")"
tmux split-window -v -t "${session}:0.2" "tail -n +1 -F $(printf '%q' "$run_dir/streams/gpu2.log")"
tmux split-window -v -t "${session}:0.3" "tail -n +1 -F $(printf '%q' "$run_dir/streams/gpu3.log")"
tmux select-layout -t "$session" main-vertical
echo "attach with: tmux attach -t ${session}"
