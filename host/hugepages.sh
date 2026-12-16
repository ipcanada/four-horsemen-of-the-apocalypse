#!/usr/bin/env bash
# Reserve 1 GiB hugepages per NUMA node for the GPU guests.
# Without --apply this only prints the sysfs paths. It never lowers a count
# unless --allow-decrease is also passed.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
apply=0
allow_decrease=0
inv=""
node=""
count=""
size_kib="1048576"

usage() {
  cat <<'EOF'
usage: hugepages.sh [--apply] [--allow-decrease] --inventory FILE
       hugepages.sh [--apply] [--allow-decrease] --node N --count PAGES [--size-kib KIB]

The inventory form refuses to run while PCI or NUMA values are still REPLACE_ME.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply) apply=1 ;;
    --allow-decrease) allow_decrease=1 ;;
    --inventory)
      inv="$2"
      shift
      ;;
    --node)
      node="$2"
      shift
      ;;
    --count)
      count="$2"
      shift
      ;;
    --size-kib)
      size_kib="$2"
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

plan=""
if [[ -n "$node" || -n "$count" ]]; then
  if [[ -z "$node" || -z "$count" ]]; then
    echo "pass both --node and --count" >&2
    exit 2
  fi
  plan="${node} ${count} ${size_kib}"
elif [[ -n "$inv" ]]; then
  if [[ ! -f "$inv" ]]; then
    echo "error: no inventory ${inv}" >&2
    exit 1
  fi
  if ! plan="$(python3 "$ROOT/vms/render.py" --inventory "$inv" --hugepage-plan)"; then
    echo "refusing to size hugepages until inventory placeholders are filled" >&2
    exit 2
  fi
else
  usage >&2
  exit 2
fi

if [[ "$apply" -eq 1 && "$(id -u)" -ne 0 ]]; then
  echo "error: --apply needs root" >&2
  exit 1
fi

while read -r plan_node plan_count plan_size; do
  [[ -n "$plan_node" ]] || continue
  if [[ ! "$plan_node" =~ ^[0-9]+$ || ! "$plan_count" =~ ^[0-9]+$ || ! "$plan_size" =~ ^[0-9]+$ ]]; then
    echo "error: refusing non-numeric hugepage plan: ${plan_node} ${plan_count} ${plan_size}" >&2
    exit 2
  fi
  target="/sys/devices/system/node/node${plan_node}/hugepages/hugepages-${plan_size}kB/nr_hugepages"
  if [[ "$apply" -eq 0 ]]; then
    echo "dry-run: ${target} = ${plan_count}"
    continue
  fi
  if [[ ! -f "$target" ]]; then
    echo "error: ${target} does not exist. See host/kernel.md for hugepagesz=1G." >&2
    exit 1
  fi
  current="$(cat "$target")"
  if [[ "$current" -gt "$plan_count" && "$allow_decrease" -eq 0 ]]; then
    echo "leaving ${target} at ${current} (above requested ${plan_count}). Pass --allow-decrease to lower it."
    continue
  fi
  if [[ "$current" == "$plan_count" ]]; then
    echo "unchanged: ${target} is ${plan_count}"
  else
    echo "$plan_count" >"$target"
    echo "set: ${target} = ${plan_count} (was ${current})"
  fi
done <<<"$plan"
