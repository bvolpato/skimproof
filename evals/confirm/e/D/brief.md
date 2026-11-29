# ivygrep optimization A/B report, 2026-07-24

Each candidate ran in an isolated worktree from `71676d2`. [u01]
The final branch combines only kept changes and needs no vector schema migration. [u02]

## Kept

- **Test-aware graph and anchor retrieval:** recall .75000 → .81944, test recall .000 → 1.000, no task regressed. CI's frozen suite requires test recall 1.0. [u03 u04]
- **Token estimate ×3/5:** median estimate/actual 1.817 → 1.092 (o200k_base); no underestimates in 30 packs. [u05]
- **Post-role target 12 → 14:** composed recall .79167 and primary .77778 → both .81944; tokens +14.7–15.9%, within budget. [u06]
- **Vector-key delta:** 100 keys took 1.05 ms/pass vs 47–48 ms warm million-row `COUNT(DISTINCT)`. Probing lost at scale (10,000: 93.23 ms); over 512 keys it falls back to full count. [u08 u09]
- **Streaming Merkle hash:** 45.01 → 14.85 ms at 1M entries, 128 MB → O(1) extra memory; digest unchanged. [u10]
- **Neural resume sparse reads:** 49.76 → 33.06 ms (200K rows, 90% complete); enabled at 75% coverage. [u11]
- **Search cache:** evicts only keys containing the changed workspace; no-op indexing retains results. [u12 u13]
- **Watcher debounce:** 2.009 s → 251.4 ms single event; bursts 750 ms, starvation cap 30 s. [u14]

## Discarded

- 24 graph relationships; always-on raw or Jaccard co-change: no recall gain. [u15 u16 u17]
- Score/token plus 15% file novelty: tokens −11.6%, recall fell to .75000. [u18]
- M16/add64 ANN: recall@20 .790000 → .803333, but nDCG and MRR fell, enhancement 740.5 → 1,728.4 ms, warm p95 446.52 → 578.66 ms. Not permanently reproducible; patches not kept. [u19 u20]
- Global 2× overfetch: nDCG +.00536, recall +.0167, warm p50 +75%. [u21]
- Eager hash: ready time 151.4 → 453.7 ms, index 4.73 → 10.58 MB, no quality gain on an exact corpus (routing check). [u22 u23]

## Deferred

- Weighted daemon permits: starvation/deadlock risk, no mixed-load trace. A trial needs 8 and 32 search clients plus a watcher; keep only with at least 20% search-p95 gain, zero errors, under 10% freshness-lag regression. [u25 u26]
- Router/reranking: missing fit/eval split or labeled negative queries. [u27]
- Token-reduction headline: only three local tasks. [u28]

## Agent screen (Codex, three ivygrep tasks)

- Context arms: at most three extra reads. [u36]
- Expected-file recall (hits/proposed): native .875 (7/18), previous context .625 (5/13), candidate 1.000 (8/16). [u29 u32]
- Input 645,778 → 251,827 (−61.0% vs native; tasks −27.1% to −82.2%). Totals include cached/system context; **not a universal savings claim**. [u30 u31]

## Gaps and validation

Missing: cross-project tasks, no-answer queries, mixed traffic traces, long-lived cache behavior, macOS/Windows watcher latency (Linux only), broader neural datasets. [u33]
The kept stack passed `./test.sh`; after final fixes, library tests and Clippy passed. [u34 u35]
