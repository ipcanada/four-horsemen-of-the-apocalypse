#!/usr/bin/env bash
# Read-only check for the IOMMU kernel parameters. Exits 1 when one is missing.
set -euo pipefail

if [[ ! -r /proc/cmdline ]]; then
  echo "cannot read /proc/cmdline"
  exit 1
fi

cmd="$(tr '\0' ' ' </proc/cmdline)"
missing=0
for param in intel_iommu=on iommu=pt; do
  case " $cmd " in
    *" $param "*) echo "present: $param" ;;
    *)
      echo "missing: $param"
      missing=1
      ;;
  esac
done
exit "$missing"
