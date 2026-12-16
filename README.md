```
'########:'##::::'##:'########::::'########::'#######::'##::::'##:'########::
... ##..:: ##:::: ##: ##.....::::: ##.....::'##.... ##: ##:::: ##: ##.... ##:
::: ##:::: ##:::: ##: ##:::::::::: ##::::::: ##:::: ##: ##:::: ##: ##:::: ##:
::: ##:::: #########: ######:::::: ######::: ##:::: ##: ##:::: ##: ########::
::: ##:::: ##.... ##: ##...::::::: ##...:::: ##:::: ##: ##:::: ##: ##.. ##:::
::: ##:::: ##:::: ##: ##:::::::::: ##::::::: ##:::: ##: ##:::: ##: ##::. ##::
::: ##:::: ##:::: ##: ########:::: ##:::::::. #######::. #######:: ##:::. ##:
:::..:::::..:::::..::........:::::..:::::::::.......::::.......:::..:::::..::
'##::::'##::'#######::'########:::'######::'########:'##::::'##:'########:'##::: ##:::::::
 ##:::: ##:'##.... ##: ##.... ##:'##... ##: ##.....:: ###::'###: ##.....:: ###:: ##:::::::
 ##:::: ##: ##:::: ##: ##:::: ##: ##:::..:: ##::::::: ####'####: ##::::::: ####: ##:::::::
 #########: ##:::: ##: ########::. ######:: ######::: ## ### ##: ######::: ## ## ##:::::::
 ##.... ##: ##:::: ##: ##.. ##::::..... ##: ##...:::: ##. #: ##: ##...:::: ##. ####:::::::
 ##:::: ##: ##:::: ##: ##::. ##::'##::: ##: ##::::::: ##:.:: ##: ##::::::: ##:. ###:::::::
 ##:::: ##:. #######:: ##:::. ##:. ######:: ########: ##:::: ##: ########: ##::. ##:::::::
..:::::..:::.......:::..:::::..:::......:::........::..:::::..::........::..::::..::::::::
:'#######::'########::::'########:'##::::'##:'########:
'##.... ##: ##.....:::::... ##..:: ##:::: ##: ##.....::
 ##:::: ##: ##::::::::::::: ##:::: ##:::: ##: ##:::::::
 ##:::: ##: ######::::::::: ##:::: #########: ######:::
 ##:::: ##: ##...:::::::::: ##:::: ##.... ##: ##...::::
 ##:::: ##: ##::::::::::::: ##:::: ##:::: ##: ##:::::::
. #######:: ##::::::::::::: ##:::: ##:::: ##: ########:
:.......:::..::::::::::::::..:::::..:::::..::........::
:::'###::::'########:::'#######:::'######:::::'###::::'##:::::::'##:::'##:'########:::'######::'########:
::'## ##::: ##.... ##:'##.... ##:'##... ##:::'## ##::: ##:::::::. ##:'##:: ##.... ##:'##... ##: ##.....::
:'##:. ##:: ##:::: ##: ##:::: ##: ##:::..:::'##:. ##:: ##::::::::. ####::: ##:::: ##: ##:::..:: ##:::::::
'##:::. ##: ########:: ##:::: ##: ##:::::::'##:::. ##: ##:::::::::. ##:::: ########::. ######:: ######:::
 #########: ##.....::: ##:::: ##: ##::::::: #########: ##:::::::::: ##:::: ##.....::::..... ##: ##...::::
 ##.... ##: ##:::::::: ##:::: ##: ##::: ##: ##.... ##: ##:::::::::: ##:::: ##::::::::'##::: ##: ##:::::::
 ##:::: ##: ##::::::::. #######::. ######:: ##:::: ##: ########:::: ##:::: ##::::::::. ######:: ########:
..:::::..::..::::::::::.......::::......:::..:::::..::........:::::..:::::..::::::::::......:::........::
```

# four-horsemen-of-the-apocalypse

Four Qwen4-35B-A3B agents, one per RTX 3090, running as llm.asm UEFI guests.

Each guest is a bare-metal VM: it boots [llm.asm](https://github.com/alesha-pro/llm.asm) from UEFI with that 3090 passed through, and there is no Linux in the guest. An orchestrator coordinates the four agents so they collaborate on one shared board.

Host requirements:

- four RTX 3090s
- a dual-socket machine, so each guest can be pinned to the NUMA node its card hangs off
- more than 256 GB of host RAM
- an additional external power supply, so all four GPUs can run at maximum capacity

No GPU behavior in this tree has been run on target hardware. Facts below that come from the engine were read in the pinned submodule. What is still untested is in `docs/open-questions.md`.

## About llm.asm

![llm.asm bare-metal chat and GPU monitor](docs/images/llm-asm-qwen4-cyberpunk.png)

*Bare-metal chat and GPU monitor. Screenshot from [alesha-pro/llm.asm](https://github.com/alesha-pro/llm.asm) (MIT).*

[llm.asm](https://github.com/alesha-pro/llm.asm) is a bare-metal UEFI LLM engine by alesha-pro, under the MIT license. The guest has no Linux, no CUDA, no NVIDIA driver, and no libc. This repo pins it at `db1c05124aa4dfb250560f8518cd8adb46e703fe` (`third_party/llm.asm`).

At boot the UEFI image scans PCI itself (ACPI MCFG / ECAM in `00-engine/baremetal/discovery.inc`), brings up the GPU from its BARs, and starts NVIDIA's signed GSP-RM firmware (R610 on GA10x). Inference then runs hand-assembled SM86 kernels. The flagship model in that README is Qwen4-35B-A3B as an UD-IQ4_XS GGUF plus a second file, the PLE N-gram table (about 11 GiB). Upstream's quick start asks for guest RAM of at least 1.5× the combined GGUF and PLE size.

The author reports, on one RTX 3090, short-context decode of 145–150 tok/s and a peak of 153.5 tok/s (MTP K=1), with the 64K FP16 KV cache using 22,398 / 24,576 MiB of VRAM. The screenshot above is upstream's own capture at 149.0 tok/s. Those speeds are upstream claims. This repo has not measured them.

Three interfaces matter here. The 1280×800 framebuffer is the split chat and GPU monitor in the screenshot. COM1 is the serial console, and it prints the boot bearer token (`NET: Bearer` and 32 hex digits). Port 8080 is a plaintext OpenAI-compatible HTTP/SSE API (`/v1/chat/completions`); protected routes need that bearer token.

The limits are why there is one VM per GPU. The PCI scan keeps only the first matching GPU (`gpu_ecam` is set once). The runtime is a polled loop on the bootstrap processor, so the guest uses one CPU core. The NIC drivers are Intel e1000/e1000e (`8086:100E`, `10D3`, `100F`, `1004`) and Realtek RTL8168H (`10EC:8168`, MAC XID `0x541`) only, which is why each guest gets an emulated e1000e. Guest RAM has to be large (the 1.5× floor above), and GSP setup encodes some firmware regions as one contiguous system-memory range (`libos_region`). A single guest therefore cannot use four 3090s. Each card gets its own VM, with a large hugepage allocation on the NUMA node that owns the card.

## llama.cpp baseline

llama.cpp is optional. The llm.asm path does not require it, and `baseline/` can be ignored.

It is there for three reasons:

- It works sooner. `llama-server` is ordinary Linux with the NVIDIA driver, so the orchestrator and the four agents can collaborate before GPU passthrough, the ISO build, and the firmware boot are working.
- Troubleshooting. The orchestrator speaks only the OpenAI-compatible API, so the backend is interchangeable. Point it at `llama-server` and a failure that remains is in the orchestrator. A failure that disappears is in the llm.asm guests.
- A speed comparison. Use it to time llm.asm's claimed decode rate on your own cards. The 145–150 tok/s figures above are the author's, not a result from this tree.

## Architecture

Linux host, KVM, VFIO. Five guests: `gpu0`–`gpu3` (q35, OVMF, the llm.asm ISO, one 3090 and its HDMI audio function, one vCPU pinned to the NUMA node that owns the card, hugepages, locked memory, an emulated e1000e) and `orchestrator` (small Linux, cloud-init, no GPU). The GPU NICs and one orchestrator NIC sit on `br-horsemen`. The orchestrator's other NIC is the LAN path for SSH. Tailscale is left commented out in the seed.

```mermaid
flowchart TB
  operator[Operator SSH]
  subgraph host [dual-socket Linux host]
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

PCI addresses and NUMA nodes are inventory fields. `host/discover.sh` prints them; `vms/inventory.example.yaml` ships with `REPLACE_ME` until you fill them in. Engine details that were read from the pinned tree (first GPU only, bootstrap-processor loop, e1000e, `:8080`, the 24 KiB buffer) are in `docs/architecture.md`.

## Networking

The GPU APIs exist only on `br-horsemen` (`192.168.100.0/24`). dnsmasq on the host answers DHCP from `192.168.100.1`, with DNS disabled (`port=0`) and with no default route advertised. The host nftables table `inet horsemen` drops forwarding onto or off that bridge. SSH arrives on the orchestrator's LAN NIC. Tailscale is optional and is not installed by the cloud-init seed.

```mermaid
flowchart TB
  op[Operator]
  lan[LAN]
  ts[Tailscale optional]
  op --> lan
  ts -.-> lan

  subgraph host [Linux host]
    llama["llama-server baseline<br/>127.0.0.1:8081-8084"]
    vnc["VNC listen 127.0.0.1<br/>gpu0-gpu3 :5900-5903<br/>orchestrator :5910"]
    serial["COM1 logs<br/>/var/log/horsemen/gpuN-serial.log"]
    nft["nftables inet horsemen<br/>drop forward on or off br-horsemen"]
    orch["orchestrator VM<br/>LAN NIC: SSH"]

    subgraph br ["br-horsemen 192.168.100.0/24"]
      gw["host 192.168.100.1<br/>dnsmasq, no DNS, no default route"]
      orchPriv["orchestrator private NIC<br/>192.168.100.2"]
      g0["gpu0 e1000e<br/>192.168.100.10:8080<br/>plain HTTP, bearer token"]
      g1["gpu1 e1000e<br/>192.168.100.11:8080"]
      g2["gpu2 e1000e<br/>192.168.100.12:8080"]
      g3["gpu3 e1000e<br/>192.168.100.13:8080"]
    end
  end

  lan -->|SSH| orch
  orch --- orchPriv
  gw --- orchPriv
  gw --- g0
  gw --- g1
  gw --- g2
  gw --- g3
  nft -.-> br
  vnc -.-> br
  serial -.-> br
```

The bearer token is the latest `NET: Bearer` line in each guest's serial log. The llama.cpp baseline is a host process on loopback, used while the NVIDIA driver still owns the cards, and it is not attached to `br-horsemen`.

## Orchestrator

```mermaid
flowchart LR
  You[You via SSH / tmux] --> O[Orchestrator VM]
  O <--> B[(Shared board)]
  O <--> A1[GPU0 Planner]
  O <--> A2[GPU1 Coder]
  O <--> A3[GPU2 Critic]
  O <--> A4[GPU3 Tester]
```

Each turn builds one prompt from the agent's role, the whole board, and the recent transcript, then posts it to that agent's OpenAI-compatible `/v1/chat/completions` endpoint and reads the SSE stream. The call is stateless: the full context goes out every time, which matches llm.asm resetting its shared conversation cache on an authenticated request. The board is a file (`board.json` plus `board.md`) with the task, plan, findings, open questions, code, and draft answer.

Replies update that file through tags: `PLAN:`, `CODE:`, `ISSUE:`, `FINDING:`, `QUESTION:`, `DRAFT:`, `DISPATCH:`, and `APPROVED`. Round-robin walks the agents in config order (planner, coder, critic, tester). Lead mode asks the planner for `DISPATCH:` blocks, runs those other roles at the same time, then asks the planner to merge and the critic to review. A run stops when the critic's reply contains `APPROVED`, when the round cap is hit, or when the inbox gets a line that is `/stop`. Any other inbox line is injected into the next turn. Tokens stream into per-agent files so tmux can follow them. The transcript and the final board stay in the run directory.

```sh
PYTHONPATH=orchestrator python3 -m horsemen run --dry-run \
  --task "Draft a one-VM bring-up checklist" --mode round-robin
PYTHONPATH=orchestrator python3 -m horsemen run --dry-run \
  --task "Draft a one-VM bring-up checklist" --mode lead
```

Roles default to planner, coder, critic, and tester (`orchestrator/config/roles.yaml`). Endpoints live in `orchestrator/config/example.yaml` for the guests and `baseline/endpoints.example.yaml` for llama-server. Tokens are read from `GPU*_TOKEN` or from the serial log. They are not in those files.

`orchestrator/tmux/layout.sh RUN_DIR` opens five panes: the board and your input on the left, and one `tail -F` per agent on the right.

## Layout

```
README.md  LICENSE  .gitignore
host/            VFIO, kernel params, hugepages, the private bridge, BIOS checklist
vms/             gpu-vm.xml template, render.py, example inventory, orchestrator cloud-init
images/          ISO build wrapper (outputs gitignored)
orchestrator/    Python package, roles, tmux layout, unit tests
baseline/        llama-server x4 on ports 8081-8084
third_party/llm.asm
docs/            architecture, runbook, open questions
```

## Bring-up

Full commands are in `docs/runbook.md`. The order is:

1. BIOS: VT-d, Above 4G decoding, UEFI. Resizable BAR stays optional. `host/bios-checklist.md`.
2. Host kernel (`intel_iommu=on iommu=pt`), reboot, `host/discover.sh`, fill the inventory, hugepages, private bridge. Do not bind vfio yet.
3. Optional baseline: four `llama-server` processes, one GPU each, while the NVIDIA driver still owns the cards. No power cap is applied. Skip this if you are not using `baseline/`.
4. One llm.asm guest: build the ISO, bind that card and its HDMI audio function, boot one domain, read the bearer token off the serial log.
5. The other three guests, then the orchestrator VM, then tmux and `horsemen run`.

Steps 4 and 5 are untested on this hardware.

## Security

GPU APIs stay on `br-horsemen`. Rendered GPU domains have a single e1000e NIC. VNC listens on `127.0.0.1`. `host/nftables-private-bridge.nft` drops host forwarding on or off that bridge, and the orchestrator seed sets `ip_forward=0`, so the LAN NIC is not a route to port 8080.

llm.asm speaks plaintext HTTP. The bridge is the trust boundary. The boot token is printed on COM1 as `NET: Bearer` plus 32 hex digits. `python3 -m horsemen token-from-log` reads the latest one from a serial file. Do not commit serial logs or tokens; `.gitignore` covers `*serial*.log`, `*.token`, `.env`, and `secrets/`.

`/httptools` stays off. Upstream starts remote tools disabled, and a request that includes a system message runs with tools disabled. The orchestrator always sends the role as that system message, and nothing here issues `/httptools on`.

The listener rejects bodies over 24 KiB. The orchestrator default cap is 12000 bytes so the headers still fit.

## Tests

```sh
make test
```

That runs the unit tests (a mock OpenAI server, no GPU), both dry-run modes, shellcheck, the discover script, and a render of the example inventory. The example inventory is supposed to exit 2 until the placeholders are filled.

## License

Apache-2.0, copyright 2026 Isael Pelletier. llm.asm remains under its own MIT license inside the submodule.
