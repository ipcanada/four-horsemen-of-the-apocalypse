# Open questions

Nothing below has been tried on target hardware. The engine facts cited from llm.asm were read at commit `db1c05124aa4dfb250560f8518cd8adb46e703fe`. The host this tree is written for is a dual-socket machine with four RTX 3090s, more than 256 GB of RAM, and an additional external power supply so all four GPUs can run at maximum capacity.

## GPU reset after the guest reboots

The domain XML sets `managed='yes'` on each hostdev, which asks libvirt to detach the device and reset it through vfio. RTX 3090 reset after a guest dies or reboots is a common failure (the card stays in a bad state until the host reboots, or the next `virsh start` fails). This repo does not contain a workaround and does not claim the second boot works.

## How much host RAM a Qwen4 guest needs

Upstream's quick start says guest RAM should be at least 1.5× the GGUF size, and gives 32 GiB for the single-file 35B-A3B. The Qwen4 ISO also carries an 11.5 GB PLE shard. Some GSP regions want a contiguous system-memory range (`libos_region` in the architecture notes); radix3 source frames are allowed to be discontiguous. This tree allocates 32 GiB of 1 GiB hugepages on the card's NUMA node so the guest allocation is made of large host pages. That is a choice, not a measurement. If the loader halts, raise `memory_mib` in the inventory. A host with more than 256 GB can try 48 GiB per guest: two guests on one socket is 96 GiB, and four guests plus the orchestrator still fit.

The brief's "~30 GiB physically contiguous per instance" is not a number the upstream docs state as one allocation.

## llama.cpp and the PLE shard

`llama-server` is started with a single `-m`. No second-file flag is passed, because this repo is not asserting one. If that process cannot use `UD-IQ4_XS` shard 2, fall back to `Qwen3.5-35B-A3B` Q4_K_M, which upstream llm.asm boots from one GGUF.

## DHCP, the shared fallback address, and GOP

The e1000e DHCP client is implemented upstream and falls back to `192.168.1.250/24` when no lease arrives. Four guests would then share one address. Whether our dnsmasq config actually leases four distinct addresses is untested.

Each GPU domain also has an emulated VGA marked primary, so noVNC/VNC has a framebuffer, plus the passed-through 3090. The engine binds the first NVIDIA GPU, so the emulated VGA should not become the compute device. Whether OVMF's GOP (the 1280x800 console upstream shows) lands on that virtual VGA is untested. If the serial log is alive and the VNC screen is not, trust the serial log.

## Host console

Dual-socket boards often have no iGPU. After all four 3090s are on vfio there may be no local display. How the host is reached (IPMI, a serial header, an existing SSH session) is a property of the specific machine. `video=efifb:off` is deliberately not in `host/kernel.md`.

## IOMMU groups and NUMA

`discover.sh` prints them because they are not known here. A group that contains another endpoint besides the GPU and its audio function has to be handled before `--apply` (the bind script refuses that case unless `--force-group`). Which socket each slot hangs off decides `numa_node` and the vCPU pin. Wrong pinning puts the guest's 32 GiB on the other CPU's memory.

## Resizable BAR and power

ReBAR is optional in the upstream quick start and untested here. An additional external power supply is part of the host requirement so all four GPUs can run at maximum capacity, and no script sets a software power cap. No script calls `nvidia-smi -pl`. Whether four 3090s at board power are stable on a given chassis is untested, and this repo is not an electrical guide.

## One ISO, four readers

All four guests are pointed at the same read-only ISO. That sharing is untested.

## Request size

llm.asm rejects an HTTP body over 24 KiB. The orchestrator default `max_request_bytes` is 12000 so the headers still fit, and it drops transcript lines to stay under the cap. A long board will be truncated. That cap is unit-tested against the byte counter, not against the real listener.

## Token capture

The string `NET: Bearer ` is in `net/net_data.inc`, and `horsemen token-from-log` parses the last 32 hex digits after it. There is no serial capture from this hardware yet. If the line is missing, protected routes are closed (upstream prints that when hardware entropy fails) and the orchestrator should stop rather than guess a token.
