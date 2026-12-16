# Bring-up

Do these in order. Steps that boot a GPU guest or move a card to vfio have not been run on target hardware. Expect to stop and read `open-questions.md` when a guest does something the XML only hopes for. The host needs four RTX 3090s, two sockets, more than 256 GB of RAM, and an additional external power supply so all four GPUs can run at maximum capacity.

## 1. BIOS

Work through `host/bios-checklist.md`. Enable VT-x, VT-d, and Above 4G decoding. Leave Resizable BAR as a later experiment.

## 2. Host, before vfio

Install the kernel parameters from `host/kernel.md` and reboot. Then:

```sh
host/check-cmdline.sh
host/discover.sh
```

Copy `vms/inventory.example.yaml` to `vms/inventory.yaml`. Fill `numa_node`, `host_cpu`, `gpu_bdf`, `audio_bdf`, and `lan_bridge` from the discover output. `audio_bdf_hint` is a guess from the sibling function; confirm it in the IOMMU group before you bind it.

```sh
host/hugepages.sh --inventory vms/inventory.yaml
host/hugepages.sh --inventory vms/inventory.yaml --apply
host/bridge.sh --inventory vms/inventory.yaml
host/bridge.sh --inventory vms/inventory.yaml --apply --restart-dnsmasq
```

Leave the GPUs on the NVIDIA driver for the next step.

## 3. llama.cpp baseline

With the driver still bound:

```sh
baseline/check-power.sh
MODEL=/path/to/model.gguf LLAMA_SERVER=/path/to/llama-server \
  baseline/start-llama-servers.sh --apply
PYTHONPATH=orchestrator python3 -m horsemen run \
  --config baseline/endpoints.example.yaml \
  --task "Say hello from each GPU" \
  --runs-dir runs/baseline-hello
baseline/stop-llama-servers.sh --apply
```

If the Qwen4 main shard will not load without the PLE file, switch `MODEL` to `Qwen3.5-35B-A3B` Q4_K_M. That fallback is the open question in `baseline/README.md`, not a tested result.

## 4. One llm.asm guest

```sh
git submodule update --init --depth 1 third_party/llm.asm
images/build-iso.sh          # plan
images/build-iso.sh --apply  # downloads weights and firmware
```

Copy the ISO to the path in the inventory. Bind one GPU and its audio function, and define only that guest (edit the inventory or pass a one-card file). `--apply` is what changes drivers and defines domains.

```sh
host/vfio-bind.sh 0000:REPLACE:00.0 0000:REPLACE:00.1
host/vfio-bind.sh --apply 0000:REPLACE:00.0 0000:REPLACE:00.1
vms/define.sh --inventory vms/inventory.yaml
vms/define.sh --inventory vms/inventory.yaml --apply
```

Start that one domain from virt-manager or `virsh start gpu0`. Watch the serial file named in the inventory for `NET: Bearer`. From the host, on the private bridge only:

```sh
curl -sS http://192.168.100.10:8080/health
PYTHONPATH=orchestrator python3 -m horsemen token-from-log /var/log/horsemen/gpu0-serial.log
```

VNC is on `127.0.0.1` and the port in the inventory. Tunnel it over SSH if you want a viewer. This repo does not start a noVNC proxy.

Confirm the guest got a DHCP address other than `192.168.1.250`. That fallback is shared by every guest and means dnsmasq did not answer.

## 5. Four guests and the orchestrator

Bind the other three cards the same way. Define all four GPU domains. Build a cloud image yourself and put it at `disk_path`, then:

```sh
vms/make-seed.sh --apply
vms/define.sh --inventory vms/inventory.yaml --apply
```

SSH to the orchestrator over the LAN NIC (Tailscale stays commented out in the seed). Copy this repo over. Install PyYAML if the seed's package list did not. Export tokens or point `serial_log` at files the orchestrator can read (the serial files are on the host, so either tail them across SSH or paste the token into `GPU0_TOKEN` and friends for the session).

```sh
mkdir -p runs/live/streams
orchestrator/tmux/layout.sh runs/live
PYTHONPATH=orchestrator python3 -m horsemen run \
  --config orchestrator/config/example.yaml \
  --task "..." \
  --runs-dir runs/live
```

In the left pane, type a line to inject it. Type `/stop` to end the run. Agent panes follow `runs/live/streams/gpuN.log`. The board is `runs/live/board.md`.

A dry run of the same loop, with no GPU and no server:

```sh
PYTHONPATH=orchestrator python3 -m horsemen run --dry-run \
  --task "Draft a one-VM bring-up checklist" --mode round-robin
PYTHONPATH=orchestrator python3 -m horsemen run --dry-run \
  --task "Draft a one-VM bring-up checklist" --mode lead
```
