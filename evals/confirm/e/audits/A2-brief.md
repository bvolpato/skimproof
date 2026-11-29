-- heading: ivygrep optimization A/B report, 2026-07-24
001 Each candidate ran in an isolated worktree from `71676d2`.
002 The final branch combines only kept changes and needs no vector schema migration.
-- heading: Kept
003 Test-aware graph and anchor retrieval: recall .75000 → .81944, test recall .000 → 1.000, no task regressed.
004 CI's frozen suite requires test recall 1.0.
005 Token estimate ×3/5: median estimate/actual 1.817 → 1.092 (o200k_base); no underestimates in 30 packs.
006 Post-role target 12 → 14: composed recall .79167 and primary .77778 → both .81944; tokens +14.7–15.9%, within budget.
007 Vector-key delta: 100 keys took 1.05 ms/pass vs 47–48 ms warm million-row `COUNT(DISTINCT)`.
008 Probing lost at scale (10,000: 93.23 ms); over 512 keys it falls back to full count.
009 Streaming Merkle hash: 45.01 → 14.85 ms at 1M entries, 128 MB → O(1) extra memory; digest unchanged.
010 Neural resume sparse reads: 49.76 → 33.06 ms (200K rows, 90% complete); enabled at 75% coverage.
011 Search cache: evicts only keys containing the changed workspace; no-op indexing retains results.
012 Watcher debounce: 2.009 s → 251.4 ms single event; bursts 750 ms, starvation cap 30 s.
-- heading: Discarded
013 24 graph relationships; always-on raw or Jaccard co-change: no recall gain.
014 Score/token plus 15% file novelty: tokens −11.6%, recall fell to .75000.
015 M16/add64 ANN: recall@20 .790000 → .803333, but nDCG and MRR fell, enhancement 740.5 → 1,728.4 ms, warm p95 446.52 → 578.66 ms.
016 Not permanently reproducible; patches not kept.
017 Global 2× overfetch: nDCG +.00536, recall +.0167, warm p50 +75%.
018 Eager hash: ready time 151.4 → 453.7 ms, index 4.73 → 10.58 MB, no quality gain on an exact corpus (routing check).
-- heading: Deferred
019 Weighted daemon permits: starvation/deadlock risk, no mixed-load trace.
020 A trial needs 8 and 32 search clients plus a watcher; keep only with at least 20% search-p95 gain, zero errors, under 10% freshness-lag regression.
021 Router/reranking: missing fit/eval split or labeled negative queries.
022 Token-reduction headline: only three local tasks.
-- heading: Agent screen (Codex, three ivygrep tasks)
023 Context arms: at most three extra reads.
024 Expected-file recall (hits/proposed): native .875 (7/18), previous context .625 (5/13), candidate 1.000 (8/16).
025 Input 645,778 → 251,827 (−61.0% vs native; tasks −27.1% to −82.2%).
026 Totals include cached/system context; not a universal savings claim.
-- heading: Gaps and validation
027 Missing: cross-project tasks, no-answer queries, mixed traffic traces, long-lived cache behavior, macOS/Windows watcher latency (Linux only), broader neural datasets.
028 The kept stack passed `./test.sh`; after final fixes, library tests and Clippy passed.