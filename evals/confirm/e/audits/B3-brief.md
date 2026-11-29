-- heading: ivygrep optimization A/B report, 2026-07-24
001 Each candidate ran in an isolated worktree from `71676d2`.
002 The final branch combines only kept changes and needs no vector schema migration.
-- heading: Kept
003 Test-aware graph and anchor retrieval: recall .750 → .819, test recall 0 → 1.0, no task regressed.
004 CI's frozen suite requires 1.0.
005 Token estimate ×3/5: median estimate/actual 1.817 → 1.092 (o200k_base); no underestimates in 30 packs.
006 Post-role target 12 → 14: composed recall .792 and primary .778 → .819 each; tokens +14.7–15.9%, within budget.
007 Curated labels: can pin relevant unchanged files to a base tree.
008 Vector-key delta: 100 keys 1.05 ms/pass vs 47–48 ms full `COUNT(DISTINCT)` at 1M rows.
009 Probing loses at scale (10,000: 93 ms); above 512 keys, full count.
010 Streaming Merkle hash: 45.0 → 14.9 ms at 1M entries, O(1) extra memory vs 128 MB; digest byte-compatible.
011 Neural resume sparse reads: 49.8 → 33.1 ms (200K rows, 90% complete); enabled at 75% coverage.
012 Fresh/incomplete stores keep sequential scans.
013 Search cache: evicts only keys containing the changed workspace; no-op indexing retains results.
014 Watcher debounce: 2.009 s → 251 ms single event; bursts 750 ms, starvation cap 30 s.
-- heading: Discarded
015 24 graph relationships; raw or Jaccard co-change: no recall gain.
016 Score/token packing: tokens −11.6%, recall fell to .750.
017 M16/add64 ANN: recall@20 .790 → .803, but nDCG and MRR fell, enhancement 741 → 1,728 ms, warm p95 447 → 579 ms.
018 Not reproducible.
019 Global 2× overfetch: nDCG +.005, recall +.017, warm p50 +75%.
020 Eager hash: ready time 151 → 454 ms, index 4.73 → 10.58 MB, quality unchanged on an exact corpus (routing check).
021 Git metadata batching: tree/status scan dominates.
-- heading: Deferred
022 Weighted daemon permits: starvation/deadlock risk, no mixed-load trace.
023 A trial needs 8 and 32 search clients plus continuous watcher; keep only with ≥20% search-p95 gain, zero errors, <10% freshness-lag regression.
024 Router/reranking: no fit/eval split or negative queries.
025 Token-reduction headline: only three local tasks.
-- heading: Agent screen (Codex, three ivygrep tasks)
026 Expected-file recall (hits/proposed): native .875 (7/18), previous context .625 (5/13), candidate 1.000 (8/16).
027 Precision .500 vs .389 native.
028 Input 645,778 → 251,827 (−61.0% vs native; tasks −27% to −82%).
029 Totals include cached/system context: not a universal savings claim.
-- heading: Gaps and validation
030 Missing: cross-project tasks, no-answer queries, mixed traffic traces, long-lived cache behavior, macOS/Windows watcher latency (Linux only), broader neural datasets.
031 The kept stack passed `./test.sh`; after final fixes, 646 library tests passed.