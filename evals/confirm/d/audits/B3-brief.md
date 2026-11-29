-- heading: How kevala works
001 kevala runs System 1 decision models (Laya, Kev, H2O-Lightning, Clef-flash, SemIf, Gemma 4) inside a web page.
002 A request is state plus typed questions (noul, choice, score).
003 The answer is a probability per option, without autoregressive text generation.
004 Nothing leaves the tab.
-- heading: Structure
005 Page → `index.js` (`load`, `decide`, `decideMany`, `dispose`) → engine worker → WebAssembly coordinator, plus WebGPU or CPU shard workers.
006 Rust core (zero dependencies; native and wasm32) holds everything that must be exact: JSON, tokenizer, templates, readouts.
007 Each family owns its template, tokenizer, readout, and converter.
008 JavaScript holds the pipeline, plugins, and GPU dispatch, but no kernels; WGSL comes from the Rust binary.
-- heading: Packs and loading
009 A `.kevala` file has a 16-byte prefix, JSON header, tokenizer, and 64-byte-aligned tensors.
010 Header offsets let the stream be split, so no worker holds bytes it does not keep.
011 Q8: int8, one f32 scale per 32 row weights.
012 BF16: unquantized, two bytes.
013 Norms, biases, small gates, and decision heads stay f32 because they lose accuracy when quantized.
014 Laya loads a commit-pinned Q8 pack.
015 Refreshed Kev, H2O-Lightning, and Clef-flash default to BF16; opt into `precision: "q8"` or `"f32"`.
016 Precision is part of cache keys.
017 Downloads use six parallel 16 MB ranges (38 vs about 24 MB/s).
018 Reloads from disk take under a second.
-- heading: Converting
019 Use `kevala convert <dir> -o out.kevala`, with `--adapter` or `--base` for LoRA; `convert-kev/semif/gemma` are aliases.
020 Architecture comes from `config.json`, then repository name or parameter count.
021 Plain Qwen3.5 or Gemma 4 defaults to direct-options.
022 Explicit `--readout` must agree.
023 Unknown or conflicting architectures, prequantized or MoE checkpoints, incomplete adapters, and incompatible readouts fail.
024 Only Laya and Kev-0.8B convert in-browser; larger outputs exceed the WebAssembly allocation limit.
025 SemIf needs no adapter; it reads 16 label logits (A–P).
-- heading: Backends
026 `backend: "auto"` tries WebGPU, else CPU (reason in `info.gpuUnavailable`).
027 Optional features have fallbacks; `gpuBaseline: true` forces them.
028 The GPU runs every transformer layer; the coordinator embeds tokens and runs the head.
029 Clef gathers embeddings on GPU and can run seven head projections there after CPU validation (`clefHead: "cpu"` is the control).
030 Workgroup-memory traffic limits int8 matmul; f16 storage made every shape 1.6–1.95x faster (rounding about 3e-4).
031 Kernel calibration is bounded; failing candidates keep the baseline.
032 `gpuKernel` bypasses it.
033 Four-lane Gated DeltaNet is 3–5x faster than one thread per column.
034 Passes under 256 tokens are split so rendering does not freeze.
035 CPU sharding (Laya only) needs no SharedArrayBuffer.
036 `kevala.profile(true)` adds per-kernel times.
-- heading: Caches
037 Kev and SemIf: questions share one state pass.
038 The 4 most recent 32–1024-token states stay resident; repeats skip the pass, extensions run only new tokens.
039 Both are exact.
040 On WebGPU, any repeated state takes 28 ms instead of 334 ms.
041 Laya, being bidirectional, can only batch.
-- heading: Fidelity
042 Parity is against upstream PyTorch: exact token ids, probabilities within tolerance.
043 Q8 Laya matches every logit within 5e-5.
044 Checked int8 packs keep every Laya, Kev, and SemIf fixture argmax; score differences are in model validation.