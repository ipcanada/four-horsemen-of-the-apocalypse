#!/usr/bin/env bash
# Read-only. Print NVIDIA PCI devices with IOMMU group and NUMA node.
# Safe to run anywhere: missing sysfs or zero GPUs is not an error.
set -euo pipefail

if [[ ! -d /sys/bus/pci/devices ]]; then
  echo "sysfs PCI is not available on this machine."
  exit 0
fi

echo "kernel cmdline:"
if [[ -r /proc/cmdline ]]; then
  tr '\0' ' ' </proc/cmdline
  echo
else
  echo "(unreadable)"
fi
echo

found=0
shopt -s nullglob
for dev in /sys/bus/pci/devices/*; do
  vendor="$(cat "$dev/vendor")"
  if [[ "$vendor" != "0x10de" ]]; then
    continue
  fi
  found=1
  bdf="${dev##*/}"
  class="$(cat "$dev/class")"
  if [[ -r "$dev/numa_node" ]]; then
    numa="$(cat "$dev/numa_node")"
  else
    numa="unknown"
  fi
  driver="none"
  if [[ -L "$dev/driver" ]]; then
    driver="$(basename "$(readlink -f "$dev/driver")")"
  fi
  group="none"
  member_list=()
  if [[ -L "$dev/iommu_group" ]]; then
    group="$(basename "$(readlink -f "$dev/iommu_group")")"
    for member in /sys/kernel/iommu_groups/"$group"/devices/*; do
      member_bdf="${member##*/}"
      member_class="$(cat "$member/class")"
      member_list+=("${member_bdf} ${member_class}")
    done
  fi
  name=""
  if command -v lspci >/dev/null 2>&1; then
    name="$(lspci -D -s "$bdf" -nn 2>/dev/null | head -n 1 || true)"
  fi
  echo "bdf: ${bdf}"
  echo "class: ${class}"
  echo "numa_node: ${numa}"
  echo "iommu_group: ${group}"
  echo "driver: ${driver}"
  if [[ -n "$name" ]]; then
    echo "lspci: ${name}"
  fi
  if [[ "${#member_list[@]}" -gt 0 ]]; then
    echo "group_members:"
    printf '  %s\n' "${member_list[@]}"
  else
    echo "group_members: (no IOMMU group; intel_iommu may be off)"
  fi
  if [[ "$class" == 0x03* ]]; then
    slot="${bdf%.*}"
    audio=""
    for member in /sys/bus/pci/devices/"${slot}".*; do
      member_bdf="${member##*/}"
      member_class="$(cat "$member/class")"
      if [[ "$member_class" == 0x0403* ]]; then
        audio="$member_bdf"
      fi
    done
    if [[ -n "$audio" ]]; then
      echo "audio_bdf_hint: ${audio}"
    fi
  fi
  echo
done

if [[ "$found" -eq 0 ]]; then
  echo "no NVIDIA PCI devices (vendor 10de) found"
fi
