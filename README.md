# four-horsemen-of-the-apocalypse

Four Qwen4-35B-A3B agents on a the host (dual socket, more than 256 GB RAM, four RTX 3090s, an additional external power supply), plus a small orchestrator that makes them share one board.

Each agent is a [llm.asm](https://github.com/alesha-pro/llm.asm) UEFI guest with one 3090 passed through. The engine is pinned as a submodule at `db1c05124aa4dfb250560f8518cd8adb46e703fe`. The same orchestrator talks to llama.cpp `llama-server` when you want a baseline that still uses the NVIDIA driver. No GPU behavior in this tree has been run on the the host. What was checked in the engine source is separated from what is still an open question in `docs/open-questions.md`.

## Architecture

Linux host, KVM, VFIO. Five guests: `gpu0`–`gpu3` (q35, OVMF, the llm.asm ISO, one 3090 and its HDMI audio function, one vCPU pinned to the NUMA node that owns the card, hugepages, locked memory, an emulated e1000e) and `orchestrator` (small Linux, cloud-init, no GPU). The GPU NICs and one orchestrator NIC sit on `br-horsemen`. The orchestrator's other NIC is the LAN path for SSH. Tailscale is left commented out in the seed.

```mermaid
flowchart TB
  operator[Operator SSH]
  subgraph host [the host Linux host]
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
3. Baseline: four `llama-server` processes, one GPU each, while the NVIDIA driver still owns the cards. No power cap is applied.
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
