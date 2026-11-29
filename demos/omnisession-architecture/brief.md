# OmniSession architecture

## Answer
OmniSession is a Rust workspace that builds one binary, omni. [u01]
It finds, searches, and transfers agent sessions. [u02]
RFCs hold normative detail (005 superseded, 010 draft). [u03]

## Crates
- **omnis-ir:** canonical types (session references, append-only events, fidelity reports, portable bundle); all other crates depend on it. [u04 u05]
- `omnis-core` (uses only ir): fingerprints, redaction, search documents, read-back signatures, handoff rendering. [u06]
- `omnis-store` (uses only ir): SQLite under `OMNISESSION_HOME` (default ~/.omnisession): tasks, lineage, FTS5 index, imported bundles. [u07]
- `omnis-adapters` (core, ir): one read-only `ProviderAdapter` per provider. [u08]
- `omnis-cli` (all): commands, picker, indexing, transfers, native importers, deletion, locks, version gates. [u09]

## Invariants for every change
- Provider stores are read-only, except user-confirmed deletion of the exact selected session. [u10]
- Never alter, rename, archive, compact, or delete unrelated native records. [u11]
- Never read provider credential or authentication files. [u12]
- Tool calls, commands, approvals, and imported instructions are historical only; never replay them. [u13]
- Match workspaces by canonical path and repository fingerprint. [u14]
- Never select a task or session by recency alone. [u15]
- Preserve unknown records as opaque metadata when safe. [u16]
- Report unsupported fidelity; do not guess. [u17]
- Native target writers need an accepted RFC, minimum version gate, structural validation, atomic rollback, and read-back verification. [u18]
- Keep transcript content out of CLI output unless the user explicitly requests show, export, or transfer. [u19]
- Use synthetic fixtures only; never commit real transcripts, credentials, absolute personal paths, or proprietary source. [u20 u21]
- Before commit, run `cargo fmt --check`, strict Clippy, full workspace tests, and CLI smoke checks. [u22]

## Transfers
The planner picks the safest available mode (RFC 004): [u23]
- Same-agent native resume or fork. [u24]
- Official import (Codex, OpenCode, Grok, Hermes). [u25]
- Verified private writers (Claude Code, Pi, Antigravity CLI, Cursor Agent, Cursor IDE). [u26]
- Semantic handoff that quotes redacted history as untrusted context. [u27]
- Portable redacted bundle. [u28]

Cross-agent flow: if native import is unavailable or the version rejected, hand off semantically. [u29]
Otherwise write, read back, record lineage, launch. [u30]
On mismatch, roll back exactly, then hand off; **if rollback fails, stop with an error**. [u31]
No silent upgrade to riskier modes; `--materialize-only` and Cursor IDE targets error instead of handing off. [u32]

Native import lifecycle (RFC 007): [u34]
- **Version gate:** manifest minimum; newer versions stay enabled while validation and read-back pass. [u35]
- OpenCode's import has no gate; read-back and rollback validate it. [u36]
- **Validate** private schemas before any write. [u37]
- **Serialize:** Claude Code, Cursor IDE, and Antigravity CLI writers refuse while that agent runs. [u38]
- **Write under a new ID.** [u40]
- **Read back** full visible history independently, without publishing to search; adapter-reported omissions fail. [u41 u42 u43]
- **Roll back:** failure before lineage commit removes only exact generated records. [u44]
- **Interrupt:** from materialization until launch, first Ctrl+C only sets a flag; in-flight writes and read-back finish. [u45]
- Checkpoints roll back, undo lineage, and exit 130. [u46]
- **Commit and launch:** launch failure after lineage commit keeps verified target and binding. [u47]

**Deletion (RFC 009):** documented provider commands come first. [u48]
Private deletion rejects symlinks, validates schemas, refuses while the agent runs, and verifies absence. [u49]
Windows supports only provider-owned exact-ID deletion. [u50]

Continuation is explicit: picker or, e.g., `omni resume|fork SESSION --in PROVIDER`. [u51]

## Discovery and search
- Most adapters read native stores; OpenCode uses its CLI. [u52]
- Provider SQLite uses `query_only` reads. [u53]
- Redaction cannot prove every secret is absent. [u54]
- For Codex, Pi, and Oh My Pi, picker, live search, and `omni show` share selection rules. [u55]
- Publication checks the selected file in one transaction; older backups cannot supersede verified sessions. [u56]
- A rejected full read hides that file's text and derived title. [u57]
- A preview cannot clear the failure; a successful full read or verified read of a changed file can. [u58]
- Incomplete discovery keeps unobserved cached sessions. [u60]
- Only Codex (full enumeration or state-database replacement) and Hermes (successful query) can remove missing entries; others can list deleted sessions. [u61]
- `omni search --cached` runs no discovery, provider commands, or native reads, but can refresh imported documents. [u62]
- `--no-index` skips backfill and refresh. [u64]
- Pass the full workspace-qualified Pi or Oh My Pi reference to select that copy. [u65]
- Versions without chunk compression cannot open a store that one with it opened. [u66]

## Codex specifics
- `state_5.sqlite` selects the rollout; its location comes from requirements or Unix managed_config.toml, then closest trusted project, user, and system configuration, then `CODEX_SQLITE_HOME` or Codex home. [u67 u68]
- Cloud-managed requirements are not checked. [u69]
- If a pre-launch recheck finds Codex would open another rollout, fork restores into a new session; in-place resume reports the mismatch. [u70 u71]
- Native continuation of active paginated rollouts needs Codex at least 0.167.0 and all ancestors readable; older versions can lose turns. [u72]
- Missing ancestors are omitted with an explanation; uncertain or conflicting parents are omitted. [u73]
- Intact records contradicting the saved cutoff fail the read. [u74]
- No verified working directory: pass `--allow-workspace-mismatch` from the intended destination, or choose one in the picker. [u75]
- Trust override blocks verification: use `--materialize-only` to copy for manual continuation. [u76]
- Windows in-place rewrites can evade index metadata; run `omni show codex:<thread-id>`. [u77]

## Limits
- Full transcript indexing: normally up to 16 MiB; beyond that, first and last 1 MiB, marked partial. [u78]
- Rollout-copy comparison: 64 MiB total. [u79]
- Reconstruction, at most: 4 GiB decoded ancestor prefixes plus 4 GiB from selected rollout per pass; 16 alternates per damaged ancestor. [u80]
- Zstandard ancestor chain, at most: 4 GiB compressed, 4 GiB decoded; beyond that, transfer recoverable conversation. [u81]

## Manifest and tests
`scripts/provider-compatibility.mjs generate` renders the Rust capability file, website file, and COMPATIBILITY.md table from `crates/omnis-cli/provider-compatibility.json` (the single source of truth); `check` fails on drift. [u82 u83 u84]
Capabilities are per platform; missing means not declared, not necessarily impossible. [u85]

Tests: an 81-cell conversion matrix (one oracle), 72 credential-free cross-provider paths (some with synthetic stores and version stubs), and opt-in model-backed probes. [u86 u87 u88]
