# Architecture

Four Qwen4-35B-A3B guests, one per RTX 3090, on a ThinkStation P920. A fifth VM is the only thing that talks to them. Nothing in this file was measured on that machine.

```mermaid
flowchart TB
  operator[Operator SSH]
  subgraph host [P920 Linux host]
    vfio[VFIO: four RTX 3090s and HDMI audio]
    br[br-horsemen private bridge]
    g0[gpu0 UEFI llm.asm]
    g1[gpu1]
    g2[gpu2]
    g3[gpu3]
    orch[orchestrator Linux VM]
  end
  lan[LAN]
  operator --> orch
  orch --- br
  g0 --- br
  g1 --- br
  g2 --- br
  g3 --- br
  vfio --> g0
  vfio --> g1
  vfio --> g2
  vfio --> g3
  orch --- lan
```

The GPU guests boot the pinned [llm.asm](https://github.com/alesha-pro/llm.asm) ISO (`third_party/llm.asm`, commit `db1c05124aa4dfb250560f8518cd8adb46e703fe`). Each guest is q35 + OVMF, one passed-through 3090 and its HDMI audio function, one pinned vCPU, hugepage-backed RAM, and one emulated e1000e on `br-horsemen`.

## What the pinned engine actually says

Checked in that commit, not re-run here:

- The PCI scan keeps the first matching GPU. `discovery.inc` increments `ga102_count` for every match and writes `gpu_ecam` only while it is still zero.
- The runtime is a polled loop on the bootstrap processor (`00-engine/baremetal/ARCHITECTURE.md`). The guest XML therefore has one vCPU. Upstream's own QEMU notes also use one vCPU.
- Guest RAM in the upstream quick start is ">= 1.5x GGUF size (32 GiB for 35B-A3B)". This tree uses 32768 MiB of 1 GiB hugepages per GPU VM for that floor. It does not document a single 30 GiB physically contiguous allocation; see `open-questions.md`.
- VRAM for Qwen4-35B-A3B with a 64K FP16 KV cache is reported as 22,398 / 24,576 MiB in the upstream README.
- NICs: Intel e1000/e1000e (`8086:100E`, `10D3`, `100F`, `1004`) and RTL8168H (`10EC:8168`, MAC XID `0x541`). QEMU's `e1000e` is `8086:10D3`. DHCP falls back to `192.168.1.250/24` on every guest if no lease arrives, so the bridge must hand out distinct addresses before the guests boot.
- HTTP is plaintext on port 8080. `POST /v1/chat/completions` streams SSE. The boot token is printed as `NET: Bearer ` plus 32 hex digits (`net/net_data.inc`). Protected routes need `Authorization: Bearer` and `Content-Type: application/json`. The receive buffer is 24 KiB (`k_err_large`).
- Remote tools start disabled. `/httptools on` is a local console command. A request that carries a system message runs with tools disabled (`SECURITY.md`).

The ISO build inputs come from upstream `scripts/fetch_qwen4.sh`: Unsloth `Qwen4-35B-A3B-GGUF` UD-IQ4_XS shard 1, the second shard (the PLE N-gram table), NVIDIA GSP firmware `gsp_ga10x.bin` 610.43.02, and the open-gpu-kernel-modules tree at that tag. `images/build-iso.sh` passes `TARGET=nvidia-ga10x`.

## Orchestrator

The collaboration loop lives in `orchestrator/` and is drawn in the README. It does not care whether the server behind `:8080` is llm.asm or `llama-server`. It sends the full board every turn and reads tags back out of the reply.
