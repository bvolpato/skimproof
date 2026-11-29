# How kevala works

## Answer

kevala runs System 1 decision models (Laya, Kev, H2O-Lightning, Clef-flash, SemIf, Gemma 4) inside a web page. [u01]
A request is state plus typed questions (noul, choice, score). [u02]
The answer is a probability per option, without autoregressive text generation. [u02]
Nothing leaves the tab. [u03]

## Structure

Page → `index.js` (`load`, `decide`, `decideMany`, `dispose`) → engine worker → WebAssembly coordinator, plus WebGPU or CPU shard workers. [u04]

- **Rust core** (zero dependencies; native and wasm32) holds everything that must be exact: JSON, tokenizer, templates, readouts. [u05]
- Each family owns its template, backbone, readout, and converter. [u06]
- **JavaScript** holds the pipeline, plugins, and GPU dispatch, but no kernels; WGSL comes from the Rust binary. [u07 u08]

## Packs and loading

- A `.kevala` file has a 16-byte prefix, JSON header, tokenizer, and 64-byte-aligned tensors. [u09]
- Header offsets let the stream be split, so no worker holds bytes it does not keep. [u10]
- Q8: int8, one f32 scale per 32 row weights. [u11]
- BF16: unquantized, two bytes. [u12]
- Norms, biases, small gates, and decision heads stay f32. [u13]
- Laya loads a commit-pinned Q8 pack. [u14]
- Refreshed Kev, H2O-Lightning, and Clef-flash default to **BF16**; opt into `precision: "q8"` or `"f32"`. [u15]
- Precision is part of cache keys. [u16]
- Downloads use six parallel 16 MB ranges (reached 38 vs about 24 MB/s single-stream). [u17 u46]
- Reloads from disk take under a second. [u18]

## Converting

Use `kevala convert <dir> -o out.kevala`, with `--adapter` or `--base` for LoRA; `convert-kev/semif/gemma` are aliases. [u19 u20]

- Architecture comes from `config.json`, not repository name or parameter count. [u21]
- Plain Qwen3.5 or Gemma 4 defaults to direct-options. [u22]
- Explicit `--readout` must agree. [u23]
- Unknown or conflicting architectures, prequantized or MoE checkpoints, incomplete adapters, and incompatible readouts fail. [u24]
- Laya and Kev-0.8B can convert in-browser; larger outputs need native conversion while they exceed the WebAssembly allocation limit. [u25]
- SemIf needs no adapter; it reads label logits for up to 16 choices (A–P). [u26]

## Backends

- `backend: "auto"` tries WebGPU, else CPU (reason in `info.gpuUnavailable`). [u27]
- Optional features have fallbacks; `gpuBaseline: true` forces them. [u28]
- The GPU runs every transformer layer; the coordinator embeds tokens and runs the head. [u29]
- Clef gathers embeddings on GPU and can run seven head projections there after CPU validation (`clefHead: "cpu"` is the control). [u30]
- Workgroup-memory traffic limits int8 matmul; f16 storage made every shape 1.6–1.75x faster (rounding about 3e-4). [u31 u47]
- Qwen kernel calibration is bounded; failing candidates keep the baseline. [u32]
- `gpuKernel` bypasses automatic selection. [u33]
- Four-lane Gated DeltaNet is 3–5x faster than one thread per column. [u34 u48]
- Passes over 256 tokens are split so rendering does not freeze. [u35]
- CPU sharding (Laya only) needs no SharedArrayBuffer. [u36]
- `kevala.profile(true)` adds per-kernel times. [u37]

## Caches

- Kev and SemIf: questions share one state pass. [u38]
- Their 4 most recent 32–1024-token states stay resident; repeats skip the pass, extensions run only new tokens. [u39]
- Both are exact. [u40]
- On WebGPU, a repeated 512-token state takes 28 ms instead of 334 ms. [u41]
- Laya, being bidirectional, can only batch. [u42]

## Fidelity

Parity is against upstream PyTorch: exact token ids, probabilities within tolerance. [u43]
f32-weight Laya matches every logit within 5e-5. [u44]
Checked int8 packs keep every Laya, Kev, and SemIf fixture argmax; score differences are in model validation. [u45]
