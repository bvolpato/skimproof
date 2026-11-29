# How kevala works

kevala runs System 1 decision models (Laya, Kev, H2O-Lightning, Clef-flash, SemIf, Gemma 4) inside a web page. A request is state plus typed questions (noul, choice, score). The answer is a probability per option, without autoregressive text generation. Nothing leaves the tab.

## Structure

Page → `index.js` (`load`, `decide`, `decideMany`, `dispose`) → engine worker → WebAssembly coordinator, plus WebGPU or CPU shard workers.

- **Rust core** (zero dependencies; native and wasm32) holds everything that must be exact: JSON, tokenizer, templates, readouts. Each family owns its template, backbone, readout, and converter.
- **JavaScript** holds the pipeline, plugins, and GPU dispatch, but no kernels; WGSL comes from the Rust binary.

## Packs and loading

- A `.kevala` file has a 16-byte prefix, JSON header, tokenizer, and 64-byte-aligned tensors. Header offsets let the stream be split, so no worker holds bytes it does not keep.
- Q8: int8, one f32 scale per 32 row weights. BF16: unquantized, two bytes. Norms, biases, small gates, and decision heads stay f32.
- Laya loads a commit-pinned Q8 pack. Refreshed Kev, H2O-Lightning, and Clef-flash default to **BF16**; opt into `precision: "q8"` or `"f32"`. Precision is part of cache keys.
- Downloads use six parallel 16 MB ranges (38 vs about 24 MB/s). Reloads from disk take under a second.

## Converting

Use `kevala convert <dir> -o out.kevala`, with `--adapter` or `--base` for LoRA; `convert-kev/semif/gemma` are aliases.

- Architecture comes from `config.json`, never repository name or parameter count. Plain Qwen3.5 or Gemma 4 defaults to direct-options. Explicit `--readout` must agree.
- Unknown or conflicting architectures, prequantized or MoE checkpoints, incomplete adapters, and incompatible readouts fail.
- Laya and Kev-0.8B can convert pinned checkpoints in-browser; larger outputs need native conversion while they exceed the WebAssembly allocation limit.
- SemIf needs no adapter; it reads up to 16 label logits (A–P).

## Backends

- `backend: "auto"` tries WebGPU, else CPU (reason in `info.gpuUnavailable`). Optional features have fallbacks; `gpuBaseline: true` forces them.
- The GPU runs every transformer layer; the coordinator embeds tokens and runs the head. Clef gathers embeddings on GPU and can run seven head projections there after CPU validation (`clefHead: "cpu"` is the control).
- Workgroup-memory traffic limits int8 matmul; f16 storage made every shape 1.6–1.75x faster (rounding about 3e-4).
- Qwen kernel calibration is bounded; failing candidates keep the baseline. `gpuKernel` bypasses it.
- Four-lane Gated DeltaNet is 3–5x faster than one thread per column.
- Passes over 256 tokens are split so rendering does not freeze.
- CPU sharding (Laya only) needs no SharedArrayBuffer.
- `kevala.profile(true)` adds per-kernel times.

## Caches

- Kev and SemIf: questions share one state pass. The 4 most recent 32–1024-token states stay resident; repeats skip the pass, extensions run only new tokens. Both are exact. On WebGPU, a repeated 512-token state takes 28 ms instead of 334 ms.
- Laya, being bidirectional, can only batch.

## Fidelity

Parity is against upstream PyTorch: exact token ids, probabilities within tolerance. F32 Laya matches every logit within 5e-5. Checked int8 packs keep every Laya, Kev, and SemIf fixture argmax; score differences are in model validation.
