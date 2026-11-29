# How kevala works

kevala runs System 1 decision models (Laya, Kev, H2O-Lightning, Clef-flash, SemIf, Gemma 4) inside a web page. A request is state plus typed questions (noul, choice, score). The answer is a probability per option, without autoregressive text generation. Nothing leaves the tab.

## Structure

Page → `index.js` (`load`, `decide`, `decideMany`, `dispose`) → engine worker → WebAssembly coordinator, plus WebGPU trunk or CPU shard workers.

- **Rust core** holds everything that must be exact: JSON, tokenizer, templates, readouts.
- **JavaScript** holds the pipeline, plugins, and GPU dispatch; its GPU files hold no kernel code.

## Packs and loading

- A `.kevala` file has a JSON header, tokenizer, and 64-byte-aligned tensors. Header offsets let the stream be split, so no worker holds bytes it does not keep.
- Q8: int8, one f32 scale per 32 weights of a row. BF16: matrix weights unquantized, two bytes each. Norms, biases, small gate projections, and decision heads stay f32.
- Laya loads a commit-pinned Q8 pack. Refreshed Kev, H2O-Lightning, and Clef-flash default to **BF16**; opt into `precision: "q8"` or `"f32"`. Precision is part of each browser cache key.
- Six parallel 16 MB ranges reached 38 MB/s vs about 24 for one Hugging Face stream. Disk reloads take under a second.

## Converting

Use `kevala convert <dir> -o out.kevala`, with `--adapter` or `--base` for LoRA; `convert-kev/semif/gemma` are aliases.

- Architecture comes from `config.json`, never repository name or parameter count. Plain Qwen3.5 or Gemma 4 text decoders default to direct-options. Explicit `--readout` must agree.
- Unknown or conflicting architectures, prequantized or MoE checkpoints, incomplete adapters, and incompatible readouts fail.
- Laya and Kev-0.8B can convert in-browser; outputs exceeding the WebAssembly allocation limit need native conversion.
- SemIf needs no adapter; its prompt labels up to 16 choices (A–P).

## Backends

- `backend: "auto"` tries WebGPU, else CPU (reason in `info.gpuUnavailable`). Optional features have fallbacks; `gpuBaseline: true` forces them for testing.
- On WebGPU, the GPU runs every transformer layer; the coordinator embeds tokens and runs the head. Clef gathers embeddings into the GPU buffer and can run seven large head projections on WebGPU after CPU validation, else on CPU (`clefHead: "cpu"` for comparison).
- Workgroup-memory traffic limits int8 matmul; halving it made every shape 1.6–1.75x faster (rounding about 3e-4 relative).
- Qwen projection calibration is bounded; unsupported, slower, or invalid candidates keep the baseline. `gpuKernel` bypasses automatic selection.
- Kev/SemIf four-lane Gated DeltaNet is 3–5x faster than one thread per column.
- CPU sharding (Laya) needs no SharedArrayBuffer.
- `kevala.profile(true)` adds per-kernel times.

## Caches

- Kev and SemIf: a request's questions share one state pass. Carries of the 4 most recent 32–1024-token states stay resident; repeats skip the pass, extensions run only new tokens. Both are exact. On WebGPU, a repeated 512-token state answers in 28 ms instead of 334 ms.
- Bidirectional Laya cannot have a KV cache, but can batch.

## Fidelity

Parity is checked against upstream PyTorch: exact token ids, probabilities within tolerance. f32 Laya matches every logit within 5e-5. Checked int8 packs keep every Laya, Kev, and SemIf fixture argmax; score differences and limits are in model validation.
