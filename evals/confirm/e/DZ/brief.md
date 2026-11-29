# ivygrep optimization A/B report, 2026-07-24

Each candidate ran alone in an isolated worktree from `71676d2`. [u01]
The final branch combines only kept changes and needs no vector schema migration. [u02]

## Kept

- **Test-aware graph and anchor retrieval:** recall .75000 → .81944, test recall .000 → 1.000, no task regressed. CI now requires test recall 1.0. [u03 u04]
- **Token estimate ×3/5:** median estimate/actual 1.817 → 1.092 (o200k_base); no underestimates across 30 packs. [u05]
- **Post-role target 12 → 14:** composed recall .79167 and primary .77778 → .81944 each; tokens +14.7–15.9%, within budget. [u06]
- **Curated labels:** can pin relevant unchanged files. [u07]
- **Vector-key delta:** 100 keys 1.05 ms/pass vs 47–48 ms full `COUNT(DISTINCT)` at 1M rows. Probing lost at scale (10,000: 93.23 ms); over 512 keys it falls back to full count. [u08 u09 u10]
- **Streaming Merkle hash:** 3× faster (45.01 → 14.85 ms at 1M entries), O(1) instead of 128 MB; digest unchanged. [u11 u12]
- **Neural resume sparse reads:** 49.76 → 33.06 ms (200K rows, simulated 90% complete); enabled at 75% coverage. [u13]
- **Search cache:** evicts only keys containing the changed workspace; no-op indexing retains results. [u14 u15]
- **Watcher debounce:** 2.009 s → 251.4 ms single event; bursts 750 ms, starvation cap 30 s. [u16]

## Discarded

- 24 graph relationships; raw or Jaccard co-change: no recall gain. [u17]
- Score/token packing: tokens −11.6%, but recall fell to .75000. [u18]
- M16/add64 ANN: recall@20 .790000 → .803333, but nDCG and MRR fell, enhancement 740.5 → 1,728.4 ms, warm p95 446.52 → 578.66 ms. Not reproducible from retained tree; patch shapes and binary digests kept. [u19 u20]
- Global 2× overfetch: nDCG +.00536, recall +.0167, warm p50 +75%. [u21]
- Eager hash: ready time 151.4 → 453.7 ms, index 4.73 → 10.58 MB, no quality gain on exact corpus (a routing check). [u22 u23]
- Git metadata batching: tree/status scan dominates. [u24]

## Deferred

- Weighted daemon permits: starvation/deadlock risk, no mixed-load trace. A trial needs 8 and 32 clients plus a watcher; keep only with at least 20% search-p95 gain, zero errors, under 10% freshness-lag regression. [u25 u26]
- Router/reranking: no fit/eval split or labeled negative queries. [u27]
- Token-reduction headline: only three local tasks. [u28]

## Agent screen (Codex, three ivygrep tasks)

- Expected-file recall (hits/proposed): native .875 (7/18), previous context .625 (5/13), candidate 1.000 (8/16). [u29 u30]
- Input 645,778 → 251,827 (−61.0% vs native; tasks −27.1% to −82.2%). Totals include cached/system context: **not a universal savings claim**. [u31 u32]

## Gaps and validation

Missing: cross-project tasks, no-answer queries, mixed traffic traces, long-lived cache behavior, macOS/Windows watcher latency (Linux only), broader neural datasets. [u33]
The composed kept stack passed `./test.sh`. [u34]
