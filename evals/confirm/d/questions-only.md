d17: On WebGPU, how long does a repeated 512-token state take to answer, and how long without that reuse?
d11: When Laya is split across CPU shard workers, what does each shard hold, and how are their results combined?
d08: How does the native converter choose a checkpoint's architecture, and which clues does it deliberately ignore?
d30: Within Clef's joint head, which work can run on WebGPU and which stays in WebAssembly?
d22: If calibration of Qwen projection kernels exhausts its budget, what happens to finished checks, and what do failing candidates use?
d04: How does kevala's design let its WebGPU backend run on a device that lacks the optional features it would use?
d21: Which two kinds of model checkpoint does the native converter reject, apart from adapter, readout or identifier problems?
d14: What is the maximum number of choices that SemIf's pinned prompt supports?
d16: Across requests, how many Kev or SemIf states stay resident in the cache, and what state length qualifies?
d28: On the WebGPU backend, how is model work divided between the coordinator and the GPU?
d10: What does kevala do when a browser offers WebGPU to pages but not to workers?
d05: Which browser deployment requirement does Laya's multi-worker CPU design avoid, and why can it avoid it?
d19: Which tensors stay f32 in a .kevala pack even when the matrix weights are stored as Q8 or BF16?
d23: Which kind of computation reuse does kevala offer Laya, given that Laya cannot use a KV cache?
d12: For Kev or SemIf, what does kevala compute when a new request's state extends a cached state?
d01: What does kevala return for each typed question, and what does it avoid doing to produce it?
d18: With f32 weights, how closely does the Laya port match its reference, and over which outputs?
d13: At what granularity does the Q8 tensor format store its scales?
d15: Above what pass length does the WebGPU backend split a pass into several command buffers, and what problem does this prevent?
d25: How does SemIf's way of reading an answer differ from Kev's?
d02: What criterion decides which functionality belongs in kevala's Rust core?
d03: What makes it possible to split a .kevala pack while it streams, and what does that achieve for workers?
d24: For the checked int8 packs, what does the validation say is preserved on every Laya, Kev, and SemIf fixture, and what can still differ?
d27: How do convert-kev, convert-semif, and convert-gemma relate to the kevala convert command?
d07: How do specialized WebGPU kernels reach kevala's browser runtime?
d29: Storing widened int8 weights as f16 in workgroup memory adds rounding; why does kevala consider the accuracy cost acceptable?
d20: Which models' checkpoints can be converted in the browser, and what rules out bigger ones?
d26: Which three readouts does the single pack architecture key kev cover?
d06: What does kevala use as the reference for its parity checks, and what does it deliberately not use?
d09: Which parts of the Qwen3.5 base does Kev's conversion skip downloading, and how?
