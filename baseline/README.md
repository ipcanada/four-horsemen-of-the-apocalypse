# llama.cpp baseline

Four `llama-server` processes, one RTX 3090 each, bound to `127.0.0.1` ports 8081-8084. This is the comparison path that still uses the NVIDIA driver. Run it before `host/vfio-bind.sh` takes the cards.

```sh
# prints the four commands; does not start anything and does not set a power cap
baseline/start-llama-servers.sh

MODEL=/path/to/model.gguf LLAMA_SERVER=/path/to/llama-server \
  baseline/start-llama-servers.sh --apply
baseline/check-power.sh
baseline/stop-llama-servers.sh --apply
```

`LISTEN_HOST=0.0.0.0` is refused. The default is loopback so the baseline API is not on the LAN.

Point the orchestrator at `baseline/endpoints.example.yaml`. It speaks the same `/v1/chat/completions` stream as llm.asm.

## The second GGUF

`scripts/fetch_qwen4.sh` in the pinned llm.asm tree downloads two files from `unsloth/Qwen4-35B-A3B-GGUF` revision `3260a77d6f04ad2a5b227b1915b6a1d148140fad`:

- `UD-IQ4_XS/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf` (main, about 20.5 GB)
- `UD-IQ4_XS/Qwen4-35B-A3B-UD-IQ4_XS-00002-of-00002.gguf` (the PLE N-gram table, about 11.5 GB; upstream notes it is byte-identical to `alesha-pro`'s `ngram/Qwen4-35B-A3B-ngram-IQ4_NL.gguf`)

llm.asm's ISO build takes both (`GGUF=` and `PLE_GGUF=`). This repo does not claim `llama-server` accepts that second file. No flag is passed for it here. If a single `-m` of the main shard fails or ignores the PLE table, use a single-file `Qwen3.5-35B-A3B` `Q4_K_M` instead. Upstream llm.asm documents that model as a one-file ISO (`make -C 00-engine iso MODEL=... TARGET=nvidia-ga10x`). See `docs/open-questions.md`.

`check-power.sh` only queries `nvidia-smi`. Nothing in this directory sets a power limit.
