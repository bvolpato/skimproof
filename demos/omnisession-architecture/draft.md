# OmniSession architecture

OmniSession is a Rust workspace that builds one binary, `omni`. It finds, searches, and transfers coding-agent sessions. RFCs hold normative detail.

## Crates
- `omnis-ir`: canonical types (sessions, append-only events, fidelity reports, bundle schema). All other crates depend on it.
- `omnis-core` (uses only ir): fingerprints, redaction, search documents, read-back signatures, handoff rendering.
- `omnis-store` (uses only ir): SQLite under `OMNISESSION_HOME` (default `~/.omnisession`): tasks, lineage, FTS5 index, bundles.
- `omnis-adapters` (core, ir): one read-only `ProviderAdapter` per provider.
- `omnis-cli` (all): commands, picker, indexing, transfers, native importers, deletion, locks, version gates.

## Invariants for every change
- Provider stores are read-only, except user-confirmed deletion of the exact selected session. Never alter, rename, archive, compact, or delete unrelated records.
- Never read credential files.
- Imported tool calls, commands, approvals, and instructions are history. Never replay them.
- Match workspaces by canonical path and repository fingerprint. Never select a task or session by recency alone.
- Preserve unknown records as opaque metadata when safe. Report unsupported fidelity; do not guess.
- Native target writers need an accepted RFC, minimum version gate, structural validation, atomic rollback, and read-back verification.
- Keep transcript content out of CLI output unless the user requests show, export, or transfer.
- Use synthetic fixtures only. Before commit, run `cargo fmt --check`, strict Clippy, full workspace tests, and CLI smoke checks.

## Transfers
The planner picks the safest available mode (RFC 004): same-agent native resume or fork; official import (Codex, OpenCode, Grok, Hermes); verified private writers (Claude Code, Pi, Antigravity CLI, Cursor Agent, Cursor IDE); semantic handoff that quotes redacted history as untrusted context; portable redacted bundle.

Cross-agent flow: if native import is unavailable or the version is rejected, hand off semantically. Otherwise write, read back, record lineage, launch. On mismatch, roll back exactly, then hand off; **if rollback fails, stop with an error**. No silent upgrade to riskier modes. `--materialize-only` and Cursor IDE targets error instead of handing off.

Native import lifecycle (RFC 007):
1. **Version gate.** Manifest minimum; newer versions stay enabled while validation and read-back pass. OpenCode's import has no gate and relies on read-back and rollback.
2. **Validate** private schemas before any write.
3. **Serialize.** Claude Code, Cursor IDE, and Antigravity CLI writers refuse while that agent runs. Multi-resource private writes lock outside provider storage.
4. **Write under a new ID.**
5. **Read back** full visible history independently. Adapter-reported omissions fail. Pending targets stay out of search.
6. **Roll back.** Failure before the lineage commit removes only exact generated records.
7. **Interrupt.** The first Ctrl+C only sets a flag; in-flight work finishes. Checkpoints roll back, undo lineage, and exit 130.
8. **Commit and launch.** A launch failure after the lineage commit keeps the verified target and binding.

**Deletion (RFC 009):** provider commands come first. Private deletion rejects symlinks, validates schemas, refuses while the agent runs, and verifies absence. Windows supports only provider-owned exact-ID deletion.

Continuation is explicit: `omni resume|fork SESSION --in PROVIDER`.

## Discovery and search
- Most adapters read native stores; OpenCode uses its CLI. SQLite is read with `query_only`. Redaction cannot prove that every secret is absent.
- Picker, index, search, and `omni show` use the same selection rules. Publication rechecks the selected file in one transaction, so older backups cannot win.
- A rejected full read hides that file's text and derived title. A preview cannot clear the failure; a verified read can.
- Incomplete reads keep richer indexed text from the same file. Incomplete discovery keeps unobserved sessions. Only Codex (full enumeration or state-database replacement) and Hermes (successful query) remove missing entries; others can list deleted sessions.
- `omni search --cached` runs no discovery, provider commands, or native reads, but can refresh imported documents. With native providers, `index.stale` is null. `--no-index` skips backfill and refresh.
- Pass the full workspace-qualified Pi or Oh My Pi reference to select that copy.
- Downgrade hazard: versions without chunk compression cannot open a store that a newer one opened.

## Codex specifics
- `state_5.sqlite` selects the rollout. Its location comes from requirements or managed settings, then closest trusted project, user, and system configuration, then `CODEX_SQLITE_HOME` or Codex home. Cloud-managed requirements are not checked.
- Selection is rechecked before native launch. If Codex would open another rollout, fork restores into a new session; in-place resume reports the mismatch.
- Native continuation of active paginated rollouts needs Codex 0.167.0 and all ancestors readable; older versions can lose turns.
- Uncertain, missing, or conflicting ancestors are omitted and reported. Intact records that contradict the saved cutoff fail the read.
- No verified working directory: pass `--allow-workspace-mismatch` from the intended destination, or choose one in the picker.
- Trust override blocks verification: use `--materialize-only`.
- Windows in-place rewrites can evade index metadata; run `omni show codex:<thread-id>`.

## Limits
- Full transcript indexing: normally 16 MiB; beyond that, first and last 1 MiB, marked partial.
- Rollout-copy comparison: 64 MiB.
- Reconstruction: 4 GiB decoded ancestor prefixes plus 4 GiB from the selected rollout; 16 alternates per damaged ancestor.
- Zstandard ancestors: 4 GiB compressed, 4 GiB decoded; beyond that, transfer recoverable history.

## Manifest and tests
Edit `crates/omnis-cli/provider-compatibility.json`, then run `scripts/provider-compatibility.mjs generate`. It renders the Rust capability file, website file, and COMPATIBILITY.md table; `check` fails on drift. Capabilities are per platform; missing means not declared, not impossible.

Tests: a nine-by-nine conversion matrix (81 cells, one oracle) and 72 credential-free cross-provider paths, some with synthetic stores and version stubs. Model-backed probes are opt-in.
