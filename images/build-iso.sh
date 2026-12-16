#!/usr/bin/env bash
# Build the llm.asm Qwen4 UEFI ISO from the pinned submodule.
# Without --apply this only prints the plan. --apply downloads the GGUF pair,
# GSP firmware, and open-gpu-kernel-modules blobs (tens of GB) and runs make.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$ROOT/third_party/llm.asm"
apply=0

usage() {
  cat <<'EOF'
usage: build-iso.sh [--apply]

Build host packages (not installed by this script):
  nasm binutils dosfstools mtools xorriso python3
EOF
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

if [[ ! -f "$SRC/scripts/fetch_qwen4.sh" ]]; then
  echo "third_party/llm.asm is not checked out." >&2
  echo "git submodule update --init --depth 1 third_party/llm.asm" >&2
  exit 1
fi

iso="$ROOT/images/out/llm-asm-qwen4-nvidia-ga10x.iso"
echo "Would run scripts/fetch_qwen4.sh, then:"
echo "  make -C third_party/llm.asm/00-engine/baremetal iso \\"
echo "    TARGET=nvidia-ga10x GGUF=<main shard> PLE_GGUF=<ple shard> \\"
echo "    FIRMWARE=<gsp_ga10x.bin> GSP_FIRMWARE=<gsp_ga10x.bin> \\"
echo "    MODEL=<qwen3-0.6b-q8_0.asmbin> ISO_OUT=${iso}"
if [[ "$apply" -eq 0 ]]; then
  echo "dry-run: nothing downloaded. Re-run with --apply."
  exit 0
fi

bash "$SRC/scripts/fetch_qwen4.sh"
hub="${HF_HUB_CACHE:-${HF_HOME:-$HOME/.cache/huggingface}/hub}"
main=""
ple=""
while IFS= read -r path; do
  main="$path"
  break
done < <(find "$hub" -name 'Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf' -print)
while IFS= read -r path; do
  ple="$path"
  break
done < <(find "$hub" -name 'Qwen4-35B-A3B-UD-IQ4_XS-00002-of-00002.gguf' -print)
if [[ -z "$ple" ]]; then
  while IFS= read -r path; do
    ple="$path"
    break
  done < <(find "$hub" -name 'Qwen4-35B-A3B-ngram-IQ4_NL.gguf' -print)
fi
gsp="${LLMASM_CACHE:-$HOME/.cache/llm.asm}/firmware/610.43.02/gsp_ga10x.bin"
model="$SRC/models/qwen3-0.6b-q8_0.asmbin"
for file in "$main" "$ple" "$gsp" "$model"; do
  if [[ -z "$file" || ! -f "$file" ]]; then
    echo "missing build input: ${file}" >&2
    exit 1
  fi
done
mkdir -p "$ROOT/images/out"
make -C "$SRC/00-engine/baremetal" iso \
  TARGET=nvidia-ga10x \
  GGUF="$main" \
  PLE_GGUF="$ple" \
  FIRMWARE="$gsp" \
  GSP_FIRMWARE="$gsp" \
  MODEL="$model" \
  ISO_OUT="$iso"
echo "wrote ${iso}"
