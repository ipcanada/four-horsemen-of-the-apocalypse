#!/usr/bin/env bash
# Create the host-only bridge the GPU guests and the orchestrator share.
# Without --apply this prints the plan. It does not enable IP forwarding.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
apply=0
restart_dns=0
inv="$ROOT/vms/inventory.example.yaml"

usage() {
  cat <<'EOF'
usage: bridge.sh [--apply] [--restart-dnsmasq] [--inventory FILE]

Creates the private bridge, writes a dnsmasq drop-in (DNS disabled, no
default route), and loads host/nftables-private-bridge.nft so the host
does not forward that bridge onto other interfaces.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply) apply=1 ;;
    --restart-dnsmasq) restart_dns=1 ;;
    --inventory)
      inv="$2"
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

if [[ ! -f "$inv" ]]; then
  echo "error: no inventory ${inv}" >&2
  exit 1
fi

if ! summary="$(python3 "$ROOT/vms/render.py" --inventory "$inv" --bridge-summary)"; then
  echo "error: inventory network fields are not concrete" >&2
  exit 1
fi
bridge="${summary%%$'\n'*}"
address="${summary#*$'\n'}"
if ! conf="$(python3 "$ROOT/vms/render.py" --inventory "$inv" --dnsmasq)"; then
  echo "error: could not render dnsmasq config" >&2
  exit 1
fi

echo "bridge: ${bridge}"
echo "address: ${address}"
echo "dnsmasq drop-in:"
printf '%s\n' "$conf"
echo "nft: ${ROOT}/host/nftables-private-bridge.nft"
if [[ "$bridge" != "br-horsemen" ]]; then
  echo "warning: nftables-private-bridge.nft names br-horsemen; edit it if you renamed the bridge" >&2
fi

if [[ "$apply" -eq 0 ]]; then
  echo "dry-run: no links, dnsmasq files, or nftables rules were changed"
  exit 0
fi

if [[ "$(id -u)" -ne 0 ]]; then
  echo "error: --apply needs root" >&2
  exit 1
fi

if ! ip link show "$bridge" >/dev/null 2>&1; then
  ip link add name "$bridge" type bridge
fi
if ! ip -o addr show dev "$bridge" | grep -q "inet ${address}"; then
  ip addr add "$address" dev "$bridge"
fi
ip link set "$bridge" up

if [[ ! -d /etc/dnsmasq.d ]]; then
  echo "error: /etc/dnsmasq.d is missing; install dnsmasq before --apply" >&2
  exit 1
fi
printf '%s\n' "$conf" >/etc/dnsmasq.d/horsemen.conf
echo "wrote /etc/dnsmasq.d/horsemen.conf"
if [[ "$restart_dns" -eq 1 ]]; then
  if command -v systemctl >/dev/null 2>&1; then
    systemctl restart dnsmasq
  else
    echo "error: systemctl is not available to restart dnsmasq" >&2
    exit 1
  fi
else
  echo "dnsmasq was not restarted. Re-run with --restart-dnsmasq when you want the DHCP leases live."
fi

if command -v nft >/dev/null 2>&1; then
  nft delete table inet horsemen 2>/dev/null || true
  nft -f "$ROOT/host/nftables-private-bridge.nft"
  echo "loaded nft table inet horsemen"
else
  echo "nft is not installed; the forward-drop ruleset was not loaded" >&2
  exit 1
fi
