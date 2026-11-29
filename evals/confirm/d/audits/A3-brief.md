-- heading: How kevala works
-- heading: Answer
001 kevala runs System 1 decision models (Laya, Kev, H2O-Lightning, Clef-flash, SemIf, Gemma 4) inside a web page.
002 A request is state plus typed questions (noul, choice, score).
003 The answer is a probability per option, without autoregressive text generation.
004 Nothing leaves the tab.
-- heading: Structure
005 Page → `index.js` (`load`, `decide`, `decideMany`, `dispose`) → engine worker → WebAssembly coordinator, WebGPU trunk, and CPU shard workers.
006 Rust core (zero dependencies; native and wasm32) holds everything that must be exact, including JSON, tokenizer, templates, readouts.
007 Each family owns its template, backbone, readout, and converter.
008 JavaScript holds the pipeline, plugins, and kernel-free GPU dispatch; WGSL comes from the WebAssembly binary.
-- heading: Packs and loading
009 A `.kevala` file has a 16-byte prefix, JSON header, tokenizer, and 64-byte-aligned tensors.
010 Header offsets let the stream split, so workers hold only bytes they keep.
011 Q8: int8, one f32 scale per 32 row weights.
012 BF16: unquantized matrix weights, two bytes per value.
013 Norms, biases, small gate projections, and decision heads stay f32.
014 Laya loads a commit-pinned Q8 pack.
015 Refreshed Kev, H2O-Lightning, and Clef-flash default to BF16; opt into `precision: "q8"` or `"f32"`.
016 Browser cache keys include precision.
017 Downloads use six parallel 16 MB ranges (reached 38 vs about 24 MB/s single-stream).
018 Disk reloads take under a second.
-- heading: Converting
019 Use `kevala convert <checkpoint-dir> -o out.kevala`, with `--adapter` or `--base` for adapters; `convert-kev/semif/gemma` are aliases.
020 Architecture comes from `config.json`, not repository name or parameter count.
021 Plain Qwen3.5 or Gemma 4 text decoders default to direct-options.
022 Explicit `--readout` must agree with detected architecture and supplied files.
023 Unknown or conflicting architectures, prequantized or MoE checkpoints, incomplete adapters, and incompatible readouts fail.
024 Pinned Laya and Kev-0.8B checkpoints can convert in-browser; larger outputs exceeding the WebAssembly allocation limit need native conversion.
025 SemIf needs no adapter; it reads up to 16 label logits.
-- heading: Backends
026 `backend: "auto"` tries WebGPU, else CPU (reason in `info.gpuUnavailable`).
027 Optional features have fallbacks; `gpuBaseline: true` forces them for testing.
028 WebGPU runs every transformer layer; the coordinator embeds tokens and runs the head.
029 Clef gathers embeddings and can run seven head projections on GPU after CPU validation, using CPU if relaxed-coordinator, CPU-tile-0, operand-range, or memory conditions fail.
030 Workgroup-memory traffic limits int8 matmul; halving it made every shape 1.6–1.75x faster.
031 Qwen kernel calibration is bounded; failing or slower candidates keep the baseline.
032 `gpuKernel` bypasses automatic selection.
033 Passes over 256 tokens are split so rendering does not freeze.
034 CPU sharding (Laya) needs no SharedArrayBuffer.
-- heading: Caches
035 Kev and SemIf: a request's questions share one state pass.
036 Their 4 most recent 32–1024-token state carries stay resident; repeats skip the pass, extensions run only new tokens.
037 Both are exact.
038 On WebGPU, a repeated 512-token state takes 28 instead of 334 ms.
039 Bidirectional Laya has no KV cache but can batch.
-- heading: Fidelity
040 Parity is against upstream PyTorch: exact token ids, probabilities within tolerance.
041 f32 Laya matches every PyTorch logit within 5e-5.
042 Checked int8 packs keep every Laya, Kev, and SemIf fixture argmax; score differences and limits are in model validation.