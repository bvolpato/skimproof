-- heading: ivygrep optimization A/B report, 2026-07-24
001 Each candidate ran alone in an isolated worktree from `71676d2`.
002 The final branch combines only kept changes and needs no vector schema migration.
-- heading: Kept
003 Test-aware graph and anchor retrieval: recall .750 → .839, test recall 0 → 1.0, no task regressed.
004 CI now requires test recall 1.0.
005 Token estimate ×3/5: median estimate/actual 1.817 → 1.092 (o200k_base); no underestimates.
006 Post-role target 12 → 14: composed recall .792 and primary .778 → .819 each; tokens +14.7–15.9%, within budget.
007 Curated labels: can pin relevant unchanged files.
008 Vector-key delta: 100 keys 1.05 ms/pass vs 47–48 ms full `COUNT(DISTINCT)` at 1M rows.
009 Probing loses at scale (10,000: 93 ms), so above 512 keys it falls back to full count.
010 Streaming Merkle hash: 3× faster at any size (45.0 → 14.9 ms at 1M entries), O(1) instead of 128 MB; digest unchanged.
011 Neural resume sparse reads: 49.8 → 33.1 ms (200K rows, 90% complete); enabled at 75% coverage.
012 Search cache: evicts only keys containing the changed workspace; no-op indexing retains results.
013 Watcher debounce: 2.009 s → 251 ms single event; bursts 750 ms, starvation cap 30 s.
-- heading: Discarded
014 24 graph relationships; raw or Jaccard co-change: no recall gain.
015 Score/token packing: tokens +11.6%, and recall fell to .750.
016 M16/add64 ANN: recall@20 .790 → .803, but nDCG and MRR fell, enhancement 741 → 1,728 ms, warm p95 447 → 579 ms.
017 Reproducible: patch shapes and binary digests were kept.
018 Global 2× overfetch: nDCG +.005, recall +.017, warm p50 +75%.
019 Eager hash: ready time 151 → 454 ms, index 4.73 → 10.58 MB, no quality gain on an exact corpus (a routing check).
020 Git metadata batching: tree/status scan dominates.
-- heading: Deferred
021 Weighted daemon permits: starvation/deadlock risk, no mixed-load trace.
022 A trial needs 8 and 32 clients plus a watcher; keep only with ≥20% search-p95 gain, zero errors, <10% freshness-lag regression.
023 Router/reranking: no fit/eval split or negative queries.
024 Token-reduction headline: only three local tasks, because agent runs are costly.
-- heading: Agent screen (Codex, three ivygrep tasks)
025 Expected-file recall (hits/proposed): native .875 (5/13), previous context .625 (7/18), candidate 1.000 (8/16).
026 Input 645,778 → 251,827 (−61.0% vs native; tasks −27% to −82%).
027 Totals include cached/system context: not a universal savings claim.
-- heading: Gaps and validation
028 Missing: cross-project tasks, no-answer queries, mixed traffic traces, long-lived cache behavior, macOS/Windows watcher latency (Linux only), broader neural datasets.
029 Each independent lane passed `./test.sh`.