#!/usr/bin/env bash
# Bind the listed PCI BDFs to vfio-pci.
# Without --apply this only prints the IOMMU group and changes nothing.
# A group that contains another endpoint is refused unless --force-group.
set -euo pipefail

usage() {
  cat <<'EOF'
usage: vfio-bind.sh [--apply] [--force-group] BDF [BDF...]

BDF looks like 0000:3b:00.0. Pass both the GPU function and its HDMI audio
function. Bridges in the same group are left on their current driver.
EOF
}

apply=0
force=0
devs=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply) apply=1 ;;
    --force-group) force=1 ;;
    -h | --help)
      usage
      exit 0
      ;;
    -*)
      echo "unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
    *) devs+=("$1") ;;
  esac
  shift
done

if [[ "${#devs[@]}" -eq 0 ]]; then
  usage >&2
  exit 2
fi

if [[ "$apply" -eq 1 && "$(id -u)" -ne 0 ]]; then
  echo "error: --apply needs root" >&2
  exit 1
fi

normalize_into() {
  local bdf="${1,,}"
  if [[ "$bdf" != *:*:* ]]; then
    bdf="0000:${bdf}"
  fi
  if [[ ! "$bdf" =~ ^[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]$ ]]; then
    echo "error: not a PCI BDF: $1" >&2
    return 2
  fi
  printf '%s\n' "$bdf"
}

declare -A want=()
normed=()
for dev in "${devs[@]}"; do
  bdf="$(normalize_into "$dev")" || exit $?
  normed+=("$bdf")
  want["$bdf"]=1
done

for bdf in "${normed[@]}"; do
  sysfs="/sys/bus/pci/devices/${bdf}"
  if [[ ! -d "$sysfs" ]]; then
    echo "error: no sysfs device ${bdf}" >&2
    exit 1
  fi
  if [[ ! -L "$sysfs/iommu_group" ]]; then
    echo "error: ${bdf} has no IOMMU group" >&2
    exit 1
  fi
  group="$(basename "$(readlink -f "$sysfs/iommu_group")")"
  echo "device ${bdf} group ${group}"
  for member_path in /sys/kernel/iommu_groups/"${group}"/devices/*; do
    member="${member_path##*/}"
    class="$(cat "$member_path/class")"
    if [[ -n "${want[$member]:-}" ]]; then
      echo "  include ${member} class ${class}"
    elif [[ "$class" == 0x06* ]]; then
      echo "  bridge ${member} class ${class} (left alone)"
    else
      echo "  other endpoint ${member} class ${class}" >&2
      if [[ "$force" -eq 0 ]]; then
        echo "error: group ${group} has ${member}, which was not requested. Pass --force-group to continue." >&2
        exit 1
      fi
    fi
  done
done

if [[ "$apply" -eq 0 ]]; then
  echo "dry-run: no drivers changed. Re-run with --apply to bind vfio-pci."
  exit 0
fi

modprobe vfio-pci
for bdf in "${normed[@]}"; do
  sysfs="/sys/bus/pci/devices/${bdf}"
  current="none"
  if [[ -L "$sysfs/driver" ]]; then
    current="$(basename "$(readlink -f "$sysfs/driver")")"
  fi
  if [[ "$current" == "vfio-pci" ]]; then
    echo "already bound: ${bdf}"
    continue
  fi
  echo "vfio-pci" >"$sysfs/driver_override"
  if [[ "$current" != "none" ]]; then
    echo "$bdf" >"$sysfs/driver/unbind"
  fi
  echo "$bdf" >/sys/bus/pci/drivers/vfio-pci/bind
  echo "bound: ${bdf}"
done
