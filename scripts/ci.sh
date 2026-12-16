#!/usr/bin/env bash
# Local checks: unit tests, dry-run, shellcheck, render, ignore rules.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT/orchestrator"

python3 -m unittest discover -s orchestrator/tests -v

shellcheck \
  host/*.sh \
  vms/*.sh \
  images/*.sh \
  baseline/*.sh \
  orchestrator/tmux/*.sh \
  scripts/ci.sh

python3 -m horsemen run --dry-run \
  --task "Draft a one-VM bring-up checklist" \
  --mode round-robin \
  --runs-dir /tmp/horsemen-rr
python3 -m horsemen run --dry-run \
  --task "Draft a one-VM bring-up checklist" \
  --mode lead \
  --runs-dir /tmp/horsemen-lead

host/discover.sh >/tmp/horsemen-discover.txt
host/vfio-bind.sh --help >/dev/null
host/hugepages.sh --help >/dev/null
host/bridge.sh --help >/dev/null
host/bridge.sh >/tmp/horsemen-bridge.txt
images/build-iso.sh >/tmp/horsemen-iso.txt
baseline/start-llama-servers.sh >/tmp/horsemen-llama.txt
baseline/check-power.sh >/tmp/horsemen-power.txt
orchestrator/tmux/layout.sh --print /tmp/horsemen-rr >/tmp/horsemen-layout.txt

if LISTEN_HOST=0.0.0.0 baseline/start-llama-servers.sh; then
  echo "start-llama-servers.sh should refuse 0.0.0.0" >&2
  exit 1
fi

set +e
python3 vms/render.py --inventory vms/inventory.example.yaml --out /tmp/horsemen-render
rc=$?
set -e
if [[ "$rc" -ne 2 ]]; then
  echo "example inventory should exit 2, got ${rc}" >&2
  exit 1
fi
vms/make-seed.sh --dir /tmp/horsemen-render >/dev/null

if command -v tmux >/dev/null 2>&1; then
  session="horsemen-ci-$$"
  orchestrator/tmux/layout.sh --session "$session" /tmp/horsemen-rr
  count="$(tmux list-panes -t "$session" | wc -l)"
  tmux kill-session -t "$session"
  count="${count// /}"
  if [[ "$count" -ne 5 ]]; then
    echo "expected 5 tmux panes, got ${count}" >&2
    exit 1
  fi
fi

ignored=(
  weights/a.gguf
  images/out/a.iso
  images/out/a.qcow2
  firmware/gsp_ga10x.bin
  NVIDIA-Linux.run
  secrets/a.token
  .env
  runs/x/board.json
  vms/out/gpu0.xml
  gpu0-serial.log
)
for path in "${ignored[@]}"; do
  if ! git check-ignore -q -- "$path"; then
    echo "not ignored: ${path}" >&2
    exit 1
  fi
done
if git check-ignore -q -- orchestrator/config/example.yaml; then
  echo "example config is gitignored" >&2
  exit 1
fi
