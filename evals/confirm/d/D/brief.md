# How kevala works

## Answer

kevala runs System 1 decision models (Laya, Kev, H2O-Lightning, Clef-flash, SemIf, Gemma 4) inside a web page. [u01]
A request is state plus typed questions (noul, choice, score). [u02]
The answer is a probability per option, without autoregressive text generation. [u02]
Nothing leaves the tab. [u03]

## Structure

Page → `index.js` (`load`, `decide`, `decideMany`, `dispose`) → engine worker → WebAssembly coordinator, WebGPU trunk, and CPU shard workers. [u04 u05]
- **Rust core** (zero dependencies; native and wasm32) holds everything that must be exact, including JSON, tokenizer, templates, readouts. [u06 u07]
- Each family owns its template, backbone, readout, and converter. [u07]
- **JavaScript** holds the pipeline, plugins, and kernel-free GPU dispatch; WGSL comes from the WebAssembly binary. [u08 u09 u10]

## Packs and loading

- A `.kevala` file has a 16-byte prefix, JSON header, tokenizer, and 64-byte-aligned tensors. [u11]
- Header offsets let the stream split, so workers hold only bytes they keep. [u12]
- Q8: int8, one f32 scale per 32 row weights. [u13]
- BF16: unquantized matrix weights, two bytes per value. [u14]
- Norms, biases, small gate projections, and decision heads stay f32. [u15]
- Laya loads a commit-pinned Q8 pack. [u16]
- Refreshed Kev, H2O-Lightning, and Clef-flash default to **BF16**; opt into `precision: "q8"` or `"f32"`. [u17]
- Browser cache keys include precision. [u18]
- Downloads use six parallel 16 MB ranges (reached 38 vs about 24 MB/s single-stream). [u19]
- Disk reloads take under a second. [u20]

## Converting

Use `kevala convert <checkpoint-dir> -o out.kevala`, with `--adapter` or `--base` for adapters; `convert-kev/semif/gemma` are aliases. [u21 u22 u23]
- Architecture comes from `config.json`, not repository name or parameter count. [u24]
- Plain Qwen3.5 or Gemma 4 text decoders default to direct-options. [u25]
- Explicit `--readout` must agree with detected architecture and supplied files. [u26]
- Unknown or conflicting architectures, prequantized or MoE checkpoints, incomplete adapters, and incompatible readouts fail. [u27]
- Pinned Laya and Kev-0.8B checkpoints can convert in-browser; larger outputs exceeding the WebAssembly allocation limit need native conversion. [u28]
- SemIf needs no adapter; it reads up to 16 label logits. [u29]

## Backends

- `backend: "auto"` tries WebGPU, else CPU (reason in `info.gpuUnavailable`). [u30]
- Optional features have fallbacks; `gpuBaseline: true` forces them for testing. [u31]
- WebGPU runs every transformer layer; the coordinator embeds tokens and runs the head. [u32]
- Clef gathers embeddings and can run seven head projections on GPU after CPU validation, using CPU if relaxed-coordinator, CPU-tile-0, operand-range, or memory conditions fail. [u33 u34]
- Workgroup-memory traffic limits int8 matmul; halving it made every shape 1.6–1.75x faster. [u36]
- Qwen kernel calibration is bounded; failing or slower candidates keep the baseline. [u37]
- `gpuKernel` bypasses automatic selection. [u38]
- Passes over 256 tokens are split so rendering does not freeze. [u40]
- CPU sharding (Laya) needs no SharedArrayBuffer. [u41]

## Caches

- Kev and SemIf: a request's questions share one state pass. [u43]
- Their 4 most recent 32–1024-token state carries stay resident; repeats skip the pass, extensions run only new tokens. [u44 u45]
- Both are exact. [u46]
- On WebGPU, a repeated 512-token state takes 28 instead of 334 ms. [u47]
- Bidirectional Laya has no KV cache but can batch. [u48]

## Fidelity

Parity is against upstream PyTorch: exact token ids, probabilities within tolerance. [u49]
f32 Laya matches every PyTorch logit within 5e-5. [u50]
Checked int8 packs keep every Laya, Kev, and SemIf fixture argmax; score differences and limits are in model validation. [u51]
