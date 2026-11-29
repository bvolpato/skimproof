# Optimization A/B report, 2026-07-24

Source: opportunity-ab-2026-07-24.md

## Optimization A/B report, 2026-07-24 [s0001]

[s0002] This report records independent experiments from ivygrep 71676d2.
[s0003] Each candidate started from the same commit in an isolated worktree.
[s0004] Rejected changes were removed before the next experiment.
[s0005] The final branch combines only retained changes.

## Decisions [s0006]

### Kept [s0007]

| [s0008] Area: Context relevance | Candidate: Test-aware graph and anchor retrieval | Baseline: Recall .75000; test recall .000 | Candidate: Recall .81944; test recall 1.000 | Decision: Keep. Both labeled test misses recovered; no task regressed.

| [s0009] Area: Context budget | Candidate: Calibrate deterministic estimate by 3/5 | Baseline: Estimate/actual median 1.817 on o200k_base | Candidate: 1.092; zero underestimates across 30 packs | Decision: Keep. Same selected paths with more source inside real model budgets.

| [s0010] Area: Context composition | Candidate: Raise post-role target from 12 to 14 | Baseline: Composed recall .79167; primary .77778 | Candidate: Both .81944 across repeated debug/release runs; tokens +14.7% to +15.9% | Decision: Keep. Prevents test evidence from crowding a primary file while staying inside budget.

| [s0011] Area: Context evaluation | Candidate: Curated relevance labels | Baseline: Labels had to be changed files | Candidate: Relevant unchanged paths can be pinned to a base tree | Decision: Keep. Enables expert-labeled cross-project tasks without weakening historical validation.

| [s0012] Area: Relevance CI | Candidate: Test-role gate | Baseline: Test recall visible but ungated | Candidate: Frozen suite requires 1.0 | Decision: Keep. Protects the behavior fixed in this round.

| [s0013] Area: Incremental index | Candidate: Exact vector-key delta with crossover | Baseline: Million-row COUNT(DISTINCT) took 47-48 ms warm | Candidate: 100 keys took 1.05 ms per probe pass; changes over 512 keys fall back to full count | Decision: Keep. Collision-aware small deltas win; large changes retain baseline complexity.

| [s0014] Area: Merkle finalization | Candidate: Stream root hash | Baseline: 45.01 ms and 128 MB temporary buffer at 1M entries | Candidate: 14.85 ms and O(1) extra memory | Decision: Keep. Digest is byte-compatible with existing snapshots.

| [s0015] Area: Neural resume | Candidate: Key-first sparse reads at 75% coverage | Baseline: 49.76 ms at 200K rows, 90% complete | Candidate: 33.06 ms, 33.6% faster | Decision: Keep. Fresh and incomplete stores retain sequential scans.

| [s0016] Area: Search cache | Candidate: Workspace-selective eviction | Baseline: One changed workspace cleared every cached query | Candidate: Only keys containing changed workspace are removed | Decision: Keep. Multi-workspace queries still invalidate correctly.

| [s0017] Area: Search cache | Candidate: Preserve cache after no-op indexing | Baseline: Every index request evicted results | Candidate: Zero-change manual and watcher indexes retain results | Decision: Keep. Real changes still invalidate.

| [s0018] Area: Watcher | Candidate: Adaptive debounce | Baseline: 2.009 s single-event quiet wait | Candidate: 251.4 ms, 87.5% lower; bursts use 750 ms | Decision: Keep. Bounded 30-second starvation protection remains.

[s0019] Detailed context measurements and tokenizer calibration are in context-ab-2026-07-24.md.

### Discarded or deferred [s0020]

| [s0021] Area: Context graph | Candidate: Expand 12 to 24 relationships | Result: No recall gain; tokens +4.5%; p50 +88% | Decision: Discard.

| [s0022] Area: Context packing | Candidate: Score/token plus 15% file novelty | Result: Tokens -11.6%; recall .81944 to .75000 | Decision: Discard.

| [s0023] Area: Co-change | Candidate: Always-on raw edges | Result: No recall gain; tokens +3.3%; extra Git work | Decision: Discard.

| [s0024] Area: Co-change | Candidate: Always-on Jaccard edges | Result: No recall gain; slower than baseline | Decision: Discard.

| [s0025] Area: Neural ANN | Candidate: M16/add64 quality graph | Result: Recall@20 +.0133, but nDCG -0.00535, MRR -0.00746, enhancement +133%, warm p95 +30% | Decision: Discard. Public task quality and latency override synthetic ANN recall.

| [s0026] Area: Neural ANN | Candidate: Native M16/add128, M4, M8 profiles | Result: Native build cost highest; smaller graphs reached only .061-.153 synthetic recall@10 | Decision: Discard.

| [s0027] Area: Neural search | Candidate: Global 2x ANN overfetch | Result: nDCG +.00536 and recall +.0167; warm p50 +75%, p95 +23% | Decision: Discard. Cost is global; benefit needs targeted routing.

| [s0028] Area: Readiness | Candidate: Eager hash enhancement | Result: Ready time 151.4 to 453.7 ms; index 4.73 to 10.58 MB; exact-corpus quality unchanged | Decision: Discard. Keep deferred enhancement.

| [s0029] Area: Daemon scheduling | Candidate: Weighted permits | Result: No representative mixed-load win; added starvation and deadlock risk | Decision: Defer until a mixed search/index trace exists.

| [s0030] Area: Git state | Candidate: Batch metadata commands | Result: Tree/status scan dominates; batching does not remove it | Decision: Discard.

| [s0031] Area: Neural reranking | Candidate: Router, metadata prefix, abstention | Result: Missing fit/eval split or labeled negative queries | Decision: Defer. Do not tune against evaluation data.

| [s0032] Area: Marketing | Candidate: Publish local agent-token reduction as headline | Result: Only three local historical tasks | Decision: Defer claim. Keep outcome screen, expand curated suite first.

## Real-agent outcome screen [s0033]

[s0034] Codex CLI 0.144.6 ran with user configuration and MCPs disabled, same default model, frozen historical trees, and an explicit no-modification instruction; every evaluation worktree remained clean.
[s0035] Native arm used shell/file discovery.
[s0036] Context arms had one required ig context --hash --budget 8000 call and at most three extra reads.

| [s0037] Task: Reduce indexing memory and defer neural work | Expected: 3 | Native hits / proposed: 2 / 4 | Previous context: 3 / 5 | Candidate context: 3 / 4 | Candidate input delta vs native: 298,276 to 119,948, -59.8%

| [s0038] Task: Improve web result exploration | Expected: 2 | Native hits / proposed: 2 / 7 | Previous context: 0 / 5 | Candidate context: 2 / 7 | Candidate input delta vs native: 127,078 to 92,627, -27.1%

| [s0039] Task: Speed filtered search and incremental indexing | Expected: 3 | Native hits / proposed: 3 / 7 | Previous context: 2 / 3 | Candidate context: 3 / 5 | Candidate input delta vs native: 220,424 to 39,252, -82.2%

| [s0040] Task: Aggregate | Expected: 8 | Native hits / proposed: 7 / 18 | Previous context: 5 / 13 | Candidate context: 8 / 16 | Candidate input delta vs native: 645,778 to 251,827, -61.0%

[s0041] Candidate expected-file recall is 1.000, versus .875 for native discovery and .625 for previous context behavior.
[s0042] Expected-file precision is .500, versus .389 native.
[s0043] Candidate used seven shell commands across three sessions, versus about 17 native.
[s0044] Input totals include cached/system context and are a paired agent-cost signal, not a universal token-savings claim.

## Neural profile screen [s0045]

[s0046] This section records local screening evidence for discarded arms, not a permanently reproducible benchmark artifact.
[s0047] Candidate patches and raw outputs are intentionally not tracked.
[s0048] The shape-based HNSW rule gives 256-dimension F16 neural stores the low-cost hash profile.
[s0049] A 20,000-vector random screen confirmed low exact-neighbor recall, then a three-run public task matrix tested whether denser graphs improve product outcomes.

| [s0050] Metric: nDCG@10 | M2/add8 baseline: .592033 | M16/add64: .586688

| [s0051] Metric: MRR@10 | M2/add8 baseline: .535456 | M16/add64: .528000

| [s0052] Metric: Precision@5 | M2/add8 baseline: .136000 | M16/add64: .136000

| [s0053] Metric: Recall@20 | M2/add8 baseline: .790000 | M16/add64: .803333

| [s0054] Metric: Neural enhancement | M2/add8 baseline: 740.5 ms | M16/add64: 1,728.4 ms

| [s0055] Metric: Warm p50 | M2/add8 baseline: 22.34 ms | M16/add64: 40.97 ms

| [s0056] Metric: Warm p95 | M2/add8 baseline: 446.52 ms | M16/add64: 578.66 ms

[s0057] No graph or identity migration is retained.
[s0058] Existing public outcome is better balanced than synthetic nearest-neighbor recall.

[s0059] Arm definitions were isolated source patches over 71676d2:

- [s0060] m2a8: clean behavior for 256-dimensional F16 stores, connectivity 2, add expansion 8, search expansion 64; binary SHA-256 364c540685161c7dbefbfd6b8230d92a72cc48ce6024581fb2a40776cd9aa362.

- [s0061] m16a64: explicit hash/neural store purpose, with neural 256-dimensional F16 stores at connectivity 16, add expansion 64, search expansion 64, plus a schema-2 rebuild only for affected 256-dimensional neural stores; binary SHA-256 3f93a25f442adc7932bfff42a9501fe2d34c54990505257ec09c39c5415b171b.

- [s0062] m2a8-over2: clean graph settings, but unfiltered neural ANN requests min(2 * semantic_limit, 4000) neighbors before truncating back to semantic_limit; binary SHA-256 2a7cabd62d1d2f1f1ee478fa9a3385fb8f2dec9c2aff4ccf58e2f1c242a580c3.

[s0063] Candidate patches and temporary results are not retained in repository.
[s0064] Binary digests and patch shapes above preserve audit context, but do not make discarded arms reproducible from retained tree.
[s0065] Retained tree requires no vector schema migration.

## Readiness screen [s0066]

[s0067] A deterministic 11,001-chunk corpus compared lexical-ready indexing with eager hash enhancement in separate homes.
[s0068] Both arms retained recall@20 and MRR@20 of 1.0 for the exact workload.

| [s0069] Metric: Initial index | Lexical ready: 151.45 ms | Eager hash: 151.35 ms

| [s0070] Metric: Total ready time | Lexical ready: 151.45 ms | Eager hash: 453.67 ms

| [s0071] Metric: Index size | Lexical ready: 4.73 MB | Eager hash: 10.58 MB

| [s0072] Metric: Warm engine p95 | Lexical ready: 0.410 ms | Eager hash: 1.333 ms

| [s0073] Metric: Filtered p95 | Lexical ready: 0.500 ms | Eager hash: 11.379 ms

[s0074] This small exact corpus is a routing check, not a semantic-quality benchmark.
[s0075] It supports current lexical-first, background-enhancement design.

## Index and daemon A/B methods [s0076]

[s0077] Timing-only harnesses were removed after measurement; retained regression tests cover contracts without adding benchmark-only test cost.

- [s0078] Vector cardinality: a one-million-row SQLite table with an index on vector_key compared warm COUNT(DISTINCT vector_key) against indexed presence probes.
- [s0079] Independent crossover measurements were 1.05 ms for 100 keys, 9.31 ms for 1,000, 93.23 ms for 10,000, and 231.48 ms for 25,000 per pass, versus 47-48 ms for a full count.
- [s0080] Final implementation tracks initial/final presence through 512 distinct touched keys, then stops probing and uses one full count.
- [s0081] Shared-key collisions and fallback cardinality have regression coverage.

- [s0082] Merkle finalization: an ignored release harness built one million ordered (path, hash) entries.
- [s0083] Arm A concatenated all bytes before xxh3_128; arm B fed the identical sequence through Xxh3::update. cargo test ab_streaming_root_hash --lib --release -- --ignored --nocapture measured 45.00667 ms versus 14.851959 ms and a 128,000,000-byte baseline allocation.
- [s0084] Permanent compatibility test compares both digests.

- [s0085] Neural resume: an in-memory SQLite fixture held 200,000 unique keys with 512-byte blobs and simulated 90% vector coverage.
- [s0086] Arm A read every (vector_key, text) row; arm B scanned keys then point-fetched only 20,000 missing blobs. cargo test ab_sparse_neural_resume_sqlite_reads --lib --release -- --ignored --nocapture measured 49.755035 ms versus 33.056307 ms.
- [s0087] Production selects sparse reads at 75% coverage.

- [s0088] Cache eviction: the regression fixture stores A-only, B-only, and A+B query keys.
- [s0089] Baseline global clear loses all three; candidate invalidating A retains B-only while removing A-only and combined keys.

- [s0090] No-op cache: the regression fixture indexes, caches a query, repeats indexing without changes, then checks the cached result survives.
- [s0091] Baseline fails because every successful index cleared all results; candidate clears only for nonzero indexed or deleted files.

- [s0092] Watcher debounce: an ignored Tokio harness measured wait_for_watch_quiet after one event.
- [s0093] Baseline 2-second policy took 2.009468024 s; candidate 250 ms policy took 251.357922 ms.
- [s0094] Separate policy coverage keeps bursts at 750 ms and continuous-event starvation capped at 30 seconds.

[s0095] Weighted daemon admission was stopped before a production patch because no mixed search/index workload measures fairness, and guessed acquire_many_owned weights can add head-of-line blocking.
[s0096] A future trial must cover 8 and 32 search clients plus one continuous watcher, and keep only a candidate with at least 20% search-p95 improvement, zero errors, and under 10% freshness-lag regression.
[s0097] Git metadata batching reached a narrower negative result: combining three rev-parse arguments saves at most two launches while dominant git status, ignore, and sparse-checkout scans remain separate.

## Remaining evidence gaps [s0098]

- [s0099] Cross-project curated agent tasks.
- [s0100] Current real-agent screen has three ivygrep tasks.

- [s0101] Labeled irrelevant and no-answer queries for abstention and router-regret calibration.

- [s0102] Mixed indexing/search traffic traces for weighted admission and tail-latency fairness.

- [s0103] Long-lived multi-workspace cache memory and eviction behavior under churn.

- [s0104] Watcher timing on macOS and Windows.
- [s0105] Functional behavior remains covered cross-platform; latency was measured on Linux.

- [s0106] Broader neural datasets before any graph, reranker-depth, or embedding-input migration.

## Reproduction [s0107]

[s0108] code:
```bash
uv run scripts/bench_context_retrieval.py \
  --binary target/release/ig \
  --repo . \
  --tasks-from tests/fixtures/context_retrieval_tasks.json \
  --output /tmp/context-results.json \
  --modes context

uv run scripts/bench_million_chunks.py \
  --binary target/release/ig \
  --files 1000 \
  --chunks-per-file 10 \
  --query-samples 30 \
  --output /tmp/ivygrep-readiness.json
```

## Validation [s0109]

[s0110] Independent lanes passed 640-644 Rust library tests, 19 incremental CRUD integration tests, seven context benchmark tests, all-feature Clippy with warnings denied, formatting, and focused watcher, cache, neural-resume, vector-collision, Merkle, and relevance checks.
[s0111] The composed kept stack passed ./test.sh, including 644 library tests, integration and stress lanes, frontend checks/build, and 155 Python tests.
[s0112] After final target-14 composition, vector-count crossover, and provenance fixes, 646 library tests, seven benchmark-script tests, all-feature Clippy, formatting, and diff hygiene passed; release-built frozen context gate passed before provenance-only normalization.
