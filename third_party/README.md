# third_party

`llm.asm` is a git submodule of <https://github.com/alesha-pro/llm.asm>, pinned to commit `db1c05124aa4dfb250560f8518cd8adb46e703fe` (the `main` commit reviewed while this tree was scaffolded).

```sh
git submodule update --init --depth 1 third_party/llm.asm
```

Weights, GSP firmware, and the open-gpu-kernel-modules tree are not in that commit. `images/build-iso.sh` runs upstream `scripts/fetch_qwen4.sh`, which downloads them into the Hugging Face cache and `~/.cache/llm.asm`.
