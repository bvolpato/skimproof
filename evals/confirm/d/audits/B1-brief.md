-- heading: How kevala works
001 kevala runs System 1 decision models (Laya, Kev, H2O-Lightning, Clef-flash, SemIf, Gemma 4) inside a web page.
002 A request is state plus typed questions (noul, choice, score).
003 The answer is a probability per option, without autoregressive text generation.
004 Nothing leaves the tab.
-- heading: Structure
005 Page → `index.js` (`load`, `decide`, `decideMany`, `dispose`) → engine worker → WebAssembly coordinator, plus WebGPU trunk or CPU shard workers.
006 Rust core holds everything that must be exact: JSON, tokenizer, templates, readouts.
007 JavaScript holds the pipeline, plugins, and GPU dispatch; its GPU files hold no kernel code.
-- heading: Packs and loading
008 A `.kevala` file has a JSON header, tokenizer, and 64-byte-aligned tensors.
009 Header offsets let the stream be split, so no worker holds bytes it does not keep.
010 Q8: int8, one f32 scale per 32 weights of a row.
011 BF16: matrix weights unquantized, two bytes each.
012 Norms, biases, small gate projections, and decision heads stay f32.
013 Laya loads a commit-pinned Q8 pack.
014 Refreshed Kev, H2O-Lightning, and Clef-flash default to BF16; opt into `precision: "q8"` or `"f32"`.
015 Precision is part of each browser cache key.
016 Six parallel 16 MB ranges reached 38 MB/s vs about 24 for one Hugging Face stream.
017 Disk reloads take under a second.
-- heading: Converting
018 Use `kevala convert <dir> -o out.kevala`, with `--adapter` or `--base` for LoRA; `convert-kev/semif/gemma` are aliases.
019 Architecture comes from `config.json`, never repository name or parameter count.
020 Plain Qwen3.5 or Gemma 4 text decoders default to direct-options.
021 Explicit `--readout` must agree.
022 Unknown or conflicting architectures, prequantized or MoE checkpoints, incomplete adapters, and incompatible readouts fail.
023 Laya and Kev-0.8B can convert in-browser; outputs exceeding the WebAssembly allocation limit need native conversion.
024 SemIf needs no adapter; its prompt labels up to 16 choices (A–P).
-- heading: Backends
025 `backend: "auto"` tries WebGPU, else CPU (reason in `info.gpuUnavailable`).
026 Optional features have fallbacks; `gpuBaseline: true` forces them for testing.
027 On WebGPU, the GPU runs every transformer layer; the coordinator embeds tokens and runs the head.
028 Clef gathers embeddings into the GPU buffer and can run seven large head projections on WebGPU after CPU validation, else on CPU (`clefHead: "cpu"` for comparison).
029 Workgroup-memory traffic limits int8 matmul; halving it made every shape 1.6–1.75x faster (rounding about 3e-4 relative).
030 Qwen projection calibration is bounded; unsupported, slower, or invalid candidates keep the baseline.
031 `gpuKernel` bypasses automatic selection.
032 Kev/SemIf four-lane Gated DeltaNet is 3–5x faster than one thread per column.
033 CPU sharding (Laya) needs no SharedArrayBuffer.
034 `kevala.profile(true)` adds per-kernel times.
-- heading: Caches
035 Kev and SemIf: a request's questions share one state pass.
036 Carries of the 4 most recent 32–1024-token states stay resident; repeats skip the pass, extensions run only new tokens.
037 Both are exact.
038 On WebGPU, a repeated 512-token state answers in 28 ms instead of 334 ms.
039 Bidirectional Laya cannot have a KV cache, but can batch.
-- heading: Fidelity
040 Parity is checked against upstream PyTorch: exact token ids, probabilities within tolerance. f32 Laya matches every logit within 5e-5.
041 Checked int8 packs keep every Laya, Kev, and SemIf fixture argmax; score differences and limits are in model validation.