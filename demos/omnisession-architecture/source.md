# Architecture

Source: ARCHITECTURE.md

## Architecture [s0001]

[s0002] OmniSession is a Rust workspace that builds one binary, omni.
[s0003] This page maps the crates, how session data moves through them, how transfers choose a route, and the invariants every change must keep.
[s0004] Normative detail lives in the RFCs; this page links to them instead of repeating them.

## Crates [s0005]

[s0006] code:
```mermaid
flowchart TD
  cli["omnis-cli<br/>omni binary"] --> adapters["omnis-adapters"]
  cli --> store["omnis-store"]
  cli --> core["omnis-core"]
  cli --> ir["omnis-ir"]
  adapters --> core
  adapters --> ir
  core --> ir
  store --> ir
```

| [s0007] Crate: omnis-ir | Package: omnisession-ir | Role: Canonical types shared by every crate: providers and session references, append-only events with replay policy and sensitivity, workspace snapshots, transfer modes, fidelity reports, and the portable bundle (schema 1.0).

| [s0008] Crate: omnis-core | Package: omnisession-core | Role: Provider-neutral logic: workspace capture and repository fingerprints, canonical path matching, secret redaction, terminal-safe text, bounded search documents, import trajectories and read-back signatures, semantic handoff and Markdown rendering, and fidelity reports.

| [s0009] Crate: omnis-store | Package: omnisession-store | Role: SQLite state under OMNISESSION_HOME (default ~/.omnisession): tasks, bindings, branch heads, handoff lineage, the session index, redacted trajectory chunks with FTS5 full-text search, and imported bundles. Chunk text is stored LZ4-compressed.

| [s0010] Crate: omnis-adapters | Package: omnisession-adapters | Role: One read-only adapter per provider behind the ProviderAdapter trait: installation probe, session listing, canonical read, bounded preview, and launch plans for new, resumed, and forked sessions.

| [s0011] Crate: omnis-cli | Package: omnisession-cli | Role: The omni binary: commands, session picker, search indexing, transfer orchestration, per-provider native importers, guarded deletion, private-store locks, version gates, Ctrl+C guards, and self-update.

[s0012] The workspace forbids unsafe code and builds with strict Clippy.

## Discovery and search [s0013]

- [s0014] AdapterRegistry asks each adapter to probe its installation and list sessions.
- [s0015] Listing returns metadata such as IDs, titles, workspaces, branches, and timestamps.
- [s0016] Most adapters read native stores directly.
- [s0017] OpenCode lists and exports through its official CLI.
- [s0018] The Codex adapter reads plain JSONL, native Zstandard (.jsonl.zst), and gzip (.jsonl.gz) rollouts under both sessions and archived_sessions.
- [s0019] Listing identifies each rollout from its header.
- [s0020] Indexing applies the read budget to decoded bytes.
- [s0021] The picker, search, and exact reads use the same selection rules.
- [s0022] They validate the thread ID in the file header before accepting a candidate.
- [s0023] For copies of the same rollout, they prefer the plain representation over its compressed siblings.
- [s0024] The search index records the file's identity, size, and modification time.
- [s0025] On Unix it also records inode change time.
- [s0026] The index detects a replacement file even when an atomic restore preserves its modification time.
- [s0027] If the selected copy cannot be read, search hides text and titles from a previous copy.
- [s0028] Opening a session with omni show checks the cached workspace and search text against the selected rollout.
- [s0029] OmniSession caches each rollout's metadata under OMNISESSION_HOME/cache.
- [s0030] On Linux and macOS, it reuses a header while the file identity, size, timestamps, and parser version match.
- [s0031] On Windows, it reads the header again and verifies a cached project assignment against the selected rollout because an in-place rewrite can preserve both file size and modification time.

- [s0032] Adapter status (omni adapters, omni doctor) reads paths and bounded static metadata without launching agents or desktop apps.

- [s0033] The picker renders before discovery finishes, adds results as each provider responds, and reuses cached listings from the store.
- [s0034] It tracks the 15-second Codex refresh interval separately for each CODEX_HOME.
- [s0035] Switching to a home without a current listing starts discovery immediately.
- [s0036] For Pi and Oh My Pi, the picker and index record the catalog generation before discovery.
- [s0037] The generation includes changes to the catalog and confirmed read failures.
- [s0038] Before they publish a listing, they check the generation and each listed file in one transaction.
- [s0039] If either changed, they list that provider again.
- [s0040] If a file keeps changing, they publish the sessions they can still verify, report the partial listing, and leave the provider eligible for another refresh.
- [s0041] If a previously failed session has changed, the picker confirms the selected native file and retries it in the background.

- [s0042] Indexing reads sessions that changed since the last index, builds a bounded, redacted search document in omnis-core, and stores it as overlapping chunks in the store's FTS5 index.
- [s0043] Several threads read and redact transcript-file sessions ahead of one thread that writes the index in candidate order.
- [s0044] That thread also reads the sessions of database-backed providers, one at a time.
- [s0045] Chunk text is compressed with LZ4 before it is stored.
- [s0046] Chunks that an earlier version stored as plain text stay readable and are compressed when their session is indexed again.
- [s0047] A version without chunk compression cannot open a store after a version with it has opened that store.
- [s0048] The index normally reads transcripts up to 16 MiB in full.
- [s0049] For larger transcripts, it marks coverage as partial and keeps the first and last 1 MiB of visible UTF-8 context (2 KiB per tool payload edge).
- [s0050] If an earlier index read a transcript in full, the format or timestamp upgrade reads it in full again to preserve searchable text from its middle.
- [s0051] If the source has grown beyond the provider’s full-read limit, the index stores a preview of the current source and records that limit.
- [s0052] A later pass reuses the preview until the source or format changes.
- [s0053] Hermes measures the active message content of the selected session, so unrelated data in its shared database does not force a preview.
- [s0054] The database snapshot limit applies separately.
- [s0055] Pi and Oh My Pi discovery record the identity and metadata of the open transcript.
- [s0056] When the indexer or picker stores a preview, it publishes the catalog from the same file and marks search coverage as partial.
- [s0057] Before publishing search text, titles, or workspaces, the indexer checks both the previous search document and the selected file in one SQLite write transaction.
- [s0058] If another reader published a restore or the path now points to a different file, the indexer checks the provider’s exact-ID selection again.
- [s0059] An older backup cannot supersede a verified session or its recorded read failure.
- [s0060] If a full read rejects the selected file, search and the picker hide its conversation text and derived title.
- [s0061] This also applies when the picker reads a handoff target to find its first new user message.
- [s0062] A preview of that file cannot clear the failure.
- [s0063] If a rejected duplicate disappears, the index reads the newly selected transcript in full before restoring its searchable text.
- [s0064] If the stored document, catalog, or failure identifies a competing file, the writer also checks which file the provider currently selects before it commits either a success or a failure.
- [s0065] For Pi and Oh My Pi, each index operation shares one ordered file list across disputed session IDs.
- [s0066] It scans directories and reads headers before it takes the SQLite write lock.
- [s0067] Under the lock, it checks the known paths together.
- [s0068] On Windows, directory and file write times can stay unchanged after an edit.
- [s0069] The writer repeats the bounded membership scan once per disputed batch and rechecks earlier headers before accepting the selected session.
- [s0070] If another session is appending, it can compare that file’s bounded header with the header it already read to confirm which session ID it identifies.
- [s0071] If a file denied read access, the writer checks that it is still unreadable before accepting a later file.
- [s0072] A successful full read or a verified read of a changed file can restore the conversation.
- [s0073] A bounded Oh My Pi read can use a rename when it verifies the selected branch from the rename through the leaf.
- [s0074] If its prefix reader reaches EOF, earlier records can establish that rename even when it falls outside the last 4 MiB.
- [s0075] Imported documents use their source provider’s search format.

- [s0076] omni search and the picker's full-text mode query that index.
- [s0077] Title, folder, branch, and ID matches rank before conversation matches.
- [s0078] Both parse queries with omnis_store::search_query, so quoted phrases and punctuation-joined words match the same way in metadata and conversation text.
- [s0079] If several Pi or Oh My Pi files have the same native ID, the index, picker, and live search select the same file as omni show before applying the workspace filter.

- [s0080] omni search --cached uses the stored session list and search index.
- [s0081] Indexing and the picker refresh the list.
- [s0082] A live search also stores the Pi or Oh My Pi session metadata when it indexes that file.
- [s0083] If indexing or a complete omni show confirms that a replacement transcript has an invalid parent chain, cached search hides metadata and text from the superseded file. omni show preserves cached results if the file is absent or exceeds the full-read limit.
- [s0084] Cached search runs without discovering sessions, running provider commands, or reading native transcripts.
- [s0085] It can refresh imported documents in the search scope from locally saved bundles.
- [s0086] JSON reports the number of documents rewritten in index.indexed and sets cached to true.
- [s0087] With --provider imported, index.stale counts missing or outdated documents before the refresh, including when --no-index skips indexing.
- [s0088] For searches that include native providers, index.stale is null because cached search does not check provider stores.
- [s0089] Search returns a workspace-qualified reference for each indexed Pi or Oh My Pi conversation.
- [s0090] The reference identifies the selected copy even when files share a workspace and native session ID.
- [s0091] Pass the full reference to omni show, omni handoff, or omni resume to select that copy.
- [s0092] An offline copy remains searchable in the cache and must be available before these commands can read it.
- [s0093] A legacy document with an unknown owner stays in the local index.
- [s0094] Cached search reports the missing workspace evidence.
- [s0095] A matching native file revision can establish ownership later.

[s0096] After a search document format change, a direct read such as omni show refreshes the indexed text for that native session.
[s0097] Opening an imported bundle restores its missing locator and, when needed, its search document in one transaction.
[s0098] Discovery can recover missing locators from saved bundles without indexing their text.
[s0099] A cached search reports a failed refresh if an eligible locator lacks both its source bundle and a current document.
[s0100] Live search and indexing refresh outdated documents for their selected providers.
[s0101] Cached search refreshes outdated imported documents that match the selected project and provider.
[s0102] Search with --no-index skips both backfill and refresh.

[s0103] Indexing reuses its open store to read saved bundles.
[s0104] Writes by older compatible clients still protect a native session referenced by a bundle.
[s0105] At startup, the store checks a partial index for legacy text that still needs to move into search chunks.

[s0106] Restoring a provider database can move a session's update time backwards.
[s0107] For Hermes, discovery and full or bounded reads use the latest timestamp among the session's active messages.
[s0108] If a database edit keeps the same time, opening the session checks the current text.
[s0109] A verified full read can replace the previous document even when the new search text exceeds the index’s size limit.
[s0110] Before replacing cached text, the writer checks the document it observed before reading the source.
[s0111] A concurrent replacement triggers one new read.
[s0112] If a Cursor session loses its creation and update times, the index refreshes it once with the same fallback time used by the reader.

[s0113] Antigravity can list a conversation whose catalog row reports zero steps and whose history files are absent.
[s0114] The index verifies both conditions before clearing its old search text.
[s0115] It records that the catalog supplied the empty result, so a history file that returns with the same session timestamp becomes searchable again.
[s0116] The private SQLite snapshot reads the rows that SQLite recovered through its last valid commit.
[s0117] After a normal WAL reset, old frames can remain beyond the current generation.
[s0118] A damaged current WAL can leave a readable prefix.
[s0119] If that prefix contains events, the reader returns them and reports that it could not verify the rest of the history.
[s0120] Before clearing search history from a CLI catalog entry, the reader verifies its zero-step declaration and checks for other history sources.
[s0121] An unreadable history or a missing catalog row also preserves the last verified text.
[s0122] If a JSONL restore has reached only part of the final record, both full reads and previews preserve the previous document.

[s0123] For Antigravity, OmniSession records the selected history file’s identity and contents revision with the search document or failed read.
[s0124] The revision covers the steps database’s WAL and any declared count used to interpret the history.
[s0125] The native title and workspace live in the session catalog.
[s0126] A rename or workspace move updates these fields while preserving an unchanged transcript’s search coverage.
[s0127] A direct read also refreshes the observed catalog entry.
[s0128] During a search format upgrade, opening the picker keeps the earlier full search text until the new reader finishes or confirms its read limit.
[s0129] When the selected JSONL file contains data, the read checks the paths that can outrank it.
[s0130] An empty result requires checking every possible history source.

[s0131] If a copy pauses after a complete JSONL record, later appends trigger another index pass even when the catalog timestamp stays the same.
[s0132] A steps database that arrives before its WAL becomes eligible again when the WAL arrives.
[s0133] Changes to other catalog rows leave that session’s stored revision current.

[s0134] Codex, Claude, Pi, and Oh My Pi use the transcript file’s modification time for previews and full reads.
[s0135] A change within a millisecond or a restored file with an older time triggers a refresh.
[s0136] On upgrade, the index refreshes eligible rows that lack this precision.

[s0137] When discovery is incomplete or unverified, omni index and the picker update the sessions they find and keep unobserved cached sessions and their search history.
[s0138] A workspace-scoped search updates the catalog rows it finds.
[s0139] After an Antigravity CLI or Desktop catalog check finishes, the picker reuses the result for 15 seconds in the same native home and reader version.
[s0140] If another process is checking that home, an open picker loads the catalog when the other process commits it.
[s0141] An abandoned check can be retried after the same interval.

[s0142] Desktop uses its most recent successful native listing to keep archived sessions out of the picker.
[s0143] If its conversation directory cannot be read, it keeps that listing.
[s0144] An unreadable archive annotation affects only its own session.
[s0145] Live commands return the independently verified rows and report the error.
[s0146] The picker can retain the affected session if it was previously visible in that home.
[s0147] A database without an optional summary can still be listed.
[s0148] If the summary becomes unavailable, the picker keeps the recorded title and workspace while updating the revision of the database it actually found.
[s0149] A verified summary entry supplies the declared step count for that database file in its native home.
[s0150] A direct read can update the declaration even when it keeps an older search document.
[s0151] If the summary file or its entry disappears, the reader can reuse the saved count.
[s0152] A replacement file needs its own declaration.
[s0153] An explicit smaller count, including zero, can confirm that an edit shortened the conversation.

[s0154] If the Antigravity CLI returns a partial catalog, the picker keeps omitted sessions in their recorded workspace.
[s0155] A native steps database can also arrive before its WAL.
[s0156] If the catalog declares more steps than the database contains, a direct read reports the missing steps.
[s0157] Search indexes readable partial history as a preview.
[s0158] A later read can add committed rows from the middle of that history.
[s0159] When an incomplete read omits previously indexed content from the same file, the index retains the richer search document and records any verified change to its title or workspace.

[s0160] Switching native homes triggers a fresh catalog check.
[s0161] A symlink to the same home keeps its cache key while its target is temporarily offline.
[s0162] Live search checks where indexed titles and text came from before displaying them under a selected native session.
[s0163] Cached search reads native locators, document ownership, titles and matching text in one SQLite snapshot.
[s0164] Historical entries that lack ownership records remain available through their original cached locator.
[s0165] If two homes share a session ID, the index retains each verified search document with its native home and database file.
[s0166] A later incomplete read can still use the richer document for that same file.
[s0167] An unrelated replacement file needs its own read before its body becomes searchable.
[s0168] Cached search uses the file and home recorded in the current locator.
[s0169] Search ranks eligible chunks from the shared full-text index before applying the result limit.
[s0170] The selected document also supplies its derived title for fuzzy matching and display.

[s0171] Codex can remove missing entries after it has enumerated the rollout files across all projects.
[s0172] If Codex cannot enumerate all files, it can still remove an obsolete entry when its state database identifies a replacement rollout for that thread.
[s0173] Hermes can remove missing entries after a successful query of its session database.
[s0174] Other adapters keep unobserved entries, which can include deleted sessions.

[s0175] Codex search uses the provider's session name when available.
[s0176] If the name index contains a damaged entry, search reports a warning.
[s0177] OmniSession keeps a name it previously verified for that rollout in the same Codex home until a later readable entry establishes a new name or a complete index confirms removal.
[s0178] A warning about the name index does not affect whether Codex enumerated every rollout file.

[s0179] Older indexes can contain sessions with no recorded Codex home.
[s0180] On upgrade, OmniSession checks its saved rollout headers for a unique matching home.
[s0181] The saved catalog and search document must identify the same physical file as the header cache.
[s0182] If two nested homes can discover that file, its identity cannot establish which home supplied the indexed title.
[s0183] The entry remains unassigned.
[s0184] A later listing can replace the header cache.
[s0185] If the old index has no file identifier, cached search keeps the entry unassigned even when one header matches its timestamp.
[s0186] This applies to indexes written by v0.10.1.
[s0187] The search document stays in the store until a live read can establish ownership.
[s0188] The first successful index of the selected rollout publishes its updated text and records its home together.
[s0189] Cached search and the picker show the session only in its verified home.
[s0190] Indexing an empty second home preserves the first home's entry.

[s0191] If an interrupted index saved only a catalog entry, the CLI can recover its name from an earlier readable assignment in the only home that could have selected that file.
[s0192] It applies the same redaction to the native assignment that it applied to the saved name.

[s0193] For an unnamed session, the first visible message supplies the title if the reader verified the start of the conversation and the user wrote that message.
[s0194] If a read skips records before the first message it finds, search keeps an established title for the same rollout.
[s0195] The sampled messages remain searchable.
[s0196] If a later gap could contain messages, the picker can show the verified opener but reports only the number of messages in the preview.

[s0197] An imported bundle has its own search entry.
[s0198] Opening it in the picker uses the original provider's message roles and history coverage.
[s0199] A native session with the same original ID keeps its own search history.

[s0200] Workspace matching uses canonical paths and repository fingerprints (RFC 002).
[s0201] Provider SQLite stores are read with query_only, and snapshot-based adapters copy available WAL files into private temporary storage.
[s0202] Redaction covers recognized credential fields and patterns and cannot prove every secret is absent; see SECURITY.md.

[s0203] Codex discovery and search use the workspace verified for the selected file revision.
[s0204] Indexing tracks each turn’s working directory and changes recorded in the thread’s own settings, even when it keeps only part of the conversation.
[s0205] If a damaged record could have changed the directory, the workspace stays unknown until a surviving turn records it again.
[s0206] A rollback restores the directory of the last surviving turn that established one.

[s0207] When continuing a native Codex source in any target agent, OmniSession compares repository roots and uses the source’s verified working directory, including a subdirectory within the repository. omni inspect reports the same workspace match.
[s0208] If the source has no verified absolute working directory, pass --allow-workspace-mismatch from the intended destination or choose a directory in the picker.
[s0209] A picker transfer stops if the selected file changes before OmniSession reads it for the handoff.

[s0210] After a rollback, indexing checks whether the opening request that supplied the search title still survives.
[s0211] It can replace a title derived from a discarded local request and preserve a name assigned by the provider.
[s0212] If a fork's parent history is unavailable, a surviving local request cannot establish the inherited title.

[s0213] On Windows, a program can rewrite a Codex rollout in place and restore its original size and timestamps.
[s0214] File metadata alone cannot distinguish that rewrite on a warm index pass.
[s0215] To refresh the search text from the file, run omni show codex:<thread-id>.

[s0216] Version 4 search documents saved a digest of their redacted text and a source timestamp.
[s0217] Early version 5 databases used the same schema.
[s0218] On first upgrade, OmniSession records which complete version 5 documents predate rollout identities.
[s0219] Some version 6 documents also lack a rollout identity but retain a precise timestamp.
[s0220] For these older documents, the indexer can verify the previous text against a bounded reconstruction of the current rollout at the saved timestamp.
[s0221] Each verification pass reads at most 64 MiB of decoded data and 100,000 records.
[s0222] If the text differs or the reader reaches a limit before it can verify the digest, indexing uses the ordinary head and tail.

[s0223] On Linux and macOS, Hermes reuses one validated private SQLite snapshot within an adapter instance.
[s0224] Each read checks the database and WAL sizes, timestamps, and file identities, including Unix change time.
[s0225] A changed, replaced, or missing source invalidates the cached snapshot.
[s0226] The snapshot size limit applies to cached reads too.
[s0227] Cloned adapters share the snapshot and serialize access to it.
[s0228] Other platforms make a fresh snapshot for each read.

[s0229] Codex can keep several rollout files for one thread after a revert.
[s0230] OmniSession reads the selected path from state_5.sqlite.
[s0231] A local requirements.toml can require a particular sqlite_home even when a launch profile sets another directory.
[s0232] A Unix managed_config.toml can also override ordinary configuration.
[s0233] Otherwise, the closest trusted project configuration can set sqlite_home, followed by user and system configuration.
[s0234] Codex uses /etc/codex/config.toml on Unix and OpenAI\Codex\config.toml under the system ProgramData folder on Windows.
[s0235] If no configuration sets sqlite_home, OmniSession uses CODEX_SQLITE_HOME or the Codex home.
[s0236] A relative configuration value resolves against the directory of the file that sets it.
[s0237] A relative environment value resolves against the launch directory.

[s0238] On managed Macs, OmniSession checks the SQLite directory, project trust and root markers in the forced Codex configuration.
[s0239] A forced SQLite requirement has the highest local priority.
[s0240] Settings that only change the model or interface leave the local selection in place.
[s0241] If a required configuration server could change the directory, a managed policy cannot be decoded, or Windows redirects its requirements file, OmniSession directs the user to open the thread in Codex.

[s0242] Cloud-managed requirements are outside this local lookup.
[s0243] On Unix filesystems with precise change times, OmniSession checks the database and WAL file identities before and after copying them into private temporary storage.
[s0244] Repeated lookups use the same snapshot while those files remain unchanged.
[s0245] On other filesystems, OmniSession verifies the copied database and WAL with content hashes.

[s0246] When the database selects a paginated rollout, native continuation requires a valid paginated header.
[s0247] If the selected file identifies the thread but its history mode is damaged, OmniSession can show the independently readable local turns and report the missing information.
[s0248] It can use a verified backup when the headers agree on the surviving fields and the complete decoded bodies match within the shared 64 MiB comparison limit.

[s0249] For a manually named legacy file, the database must name the file and its header must identify the selected thread.
[s0250] A manually named paginated file also needs the thread and physical rollout IDs in the filename.
[s0251] OmniSession checks compressed copies and the corresponding active or archived path for the same rollout.
[s0252] Before a native launch, OmniSession checks the selection again using the destination directory and launch profile.
[s0253] For profiles that launch Codex directly, the check applies the profile’s working directory, named configuration, project root markers, explicit sqlite_home, and changes to CODEX_SQLITE_HOME.
[s0254] If Codex would open a different rollout, a fork restores the displayed conversation into a new session.
[s0255] An in-place resume reports the mismatch and offers the fork command.
[s0256] OmniSession verifies the local Codex server before launching a restored session or sending a handoff.
[s0257] If a project trust override prevents that verification, use --materialize-only to create a copy for manual continuation.

[s0258] If the database still names an old Codex home, OmniSession extracts the recorded Windows or POSIX filename and looks for that exact rollout under the current home.
[s0259] A copy with a damaged history mode can still contain an extra turn or disagree with another copy.
[s0260] OmniSession checks those surviving records before accepting a replacement.
[s0261] It reports conflicting copies and keeps the original location out of the launch plan.
[s0262] If it cannot find a valid copy, it reports the missing selection.
[s0263] Without a selection in the database, it checks active files before archived files and uses the timestamp and rollout ID in the filename.
[s0264] If distinct active files tie for the newest timestamp and rollout ID, native Codex can select either file.
[s0265] OmniSession restores its selected conversation into a new session in that case.

[s0266] A paginated fork can inherit turns from other rollouts.
[s0267] OmniSession follows each history_base to the exact file and stops at the recorded decoded byte offset and exclusive ordinal.
[s0268] A reconstruction pass can read up to 4 GiB of decoded ancestor prefixes in total and up to 4 GiB from the selected rollout.
[s0269] Bounded previews can use a second pass to recover the selected events.
[s0270] During indexing, forks share one inventory of ancestor filenames.
[s0271] If discovery missed a parent, the batch can search both storage directories once, including files older than the listing limit.
[s0272] Recovery checks at most 16 alternate files per damaged ancestor and at most 4 GiB of bookmarked prefixes across those checks.
[s0273] For an attached thread, each check can also inspect up to four initial records to locate the visible conversation.
[s0274] Before accepting an archive, OmniSession reads the selected and recovered prefixes once more, through the saved byte offset.
[s0275] It compares intact records by ordinal and checks any identifiable bytes at the torn end of a record.

[s0276] Codex can keep parent messages as model context outside the visible conversation of an attached thread or a subagent.
[s0277] If Codex forks an attached thread while a turn is running, its cancellation marker can identify the end of the interrupted parent turns.
[s0278] A damaged header or marker ordinal does not make those turns part of the child’s conversation.
[s0279] If the saved parent prefix ends before OmniSession can establish that boundary, it omits the uncertain prefix and keeps the child’s independently readable turns.

[s0280] A subagent’s saved start ordinal can identify its first visible message even when the header ordinal is unreadable.
[s0281] OmniSession applies that cutoff to the numbered records when preparing the transcript and its working directory.
[s0282] If it cannot establish a record’s position, it omits the record and reports the gap.
[s0283] A handoff to another provider also reports that it omits the copied model context.

[s0284] If an ancestor is missing, unreadable, or part of a cycle, OmniSession keeps the independently readable child turns and explains the omission.
[s0285] It can recover a damaged header or record ordinal from a verified archive that agrees with the surviving records through the bookmark.
[s0286] Even when the preferred parent has lost its thread ID, its readable rows can rule out a conflicting archive.
[s0287] Subagents can reserve ordinals between records, so a missing ordinal can cover a range.
[s0288] An intact later ordinal or the verified archive can establish where the range ends.
[s0289] If the parent file denies access, competing copies disagree, or ownership remains uncertain, OmniSession omits that parent.
[s0290] If intact records contradict the saved byte or ordinal cutoff, the read fails.

[s0291] OmniSession uses native continuation for an active paginated rollout when Codex is at least 0.167.0 and can read all referenced ancestors.
[s0292] Older versions can lose visible turns even on standalone paginated sessions.
[s0293] If an unreadable directory or an unvisited subtree prevents OmniSession from verifying which ancestor Codex would open, OmniSession restores the available history into a new session.

[s0294] The search index records the selected rollout path and file identity.
[s0295] The next refresh replaces the retired text if Codex selects another rollout or a restore replaces the file at its original path, even when the modification time stays the same.
[s0296] When an archived ancestor is missing, the index records its rollout ID and retries after the file reappears.
[s0297] A full omni show can add messages that a bounded preview omitted.
[s0298] Cached search hides native Codex text, derived titles and workspace paths indexed before these visibility checks.
[s0299] A successful read rebuilds them.
[s0300] Provider-assigned names and imported bundles remain available during that upgrade.

[s0301] If an attached child's parent ends before its fork bookmark, Codex cannot resume the child directly.
[s0302] OmniSession can still transfer the child's visible messages and give the target a private recovery file.
[s0303] An unreadable JSON row in the child also marks the handoff as incomplete.
[s0304] The recovery file contains the readable history and the reason for the omission.

[s0305] A native Codex fork or resume must decode each Zstandard-compressed ancestor in full, even when the bookmark falls near the start.
[s0306] OmniSession verifies those streams before choosing native continuation.
[s0307] Across the ancestor chain, it reads at most 4 GiB of compressed data and checks up to 4 GiB of decoded data.
[s0308] If a stream is damaged or exceeds that budget, OmniSession transfers the recoverable conversation.
[s0309] Only records before each ancestor's bookmark can enter the transfer.

[s0310] When a shared state database selects a rollout outside the current Codex home, a local restore can have the same filename and a shorter conversation.
[s0311] If the original still exists, OmniSession requires the files to share a physical identity or have identical decoded content.
[s0312] The comparison has a 64 MiB budget across the files.
[s0313] If the original path is gone, OmniSession can still recover an unambiguous local copy.
[s0314] If access fails or the files differ, it withholds the local copy from live search and transfer.

## Transfers [s0315]

[s0316] The planner chooses the safest available mode (RFC 004):

- [s0317] Native resume or fork for the same agent, from metadata without parsing the full trajectory.

- [s0318] Official documented import: Codex app-server import, OpenCode import and export, Grok ACP session import, and Hermes SessionDB.import_sessions.

- [s0319] Verified native materialization: version-gated private writers for Claude Code, Pi, Antigravity CLI, Cursor Agent, and Cursor IDE.

- [s0320] Semantic handoff into a fresh target session, from a private handoff file that quotes redacted history as untrusted context.

- [s0321] Portable export and import through a redacted canonical bundle (RFC 008).

[s0322] code:
```mermaid
flowchart TD
  start["Source session and target agent"] --> same{"Same agent?"}
  same -->|yes| resume["Native resume or fork"]
  same -->|no| gate{"Native import available<br/>and version accepted?"}
  gate -->|no| handoff["Semantic handoff"]
  gate -->|yes| write["Write new target session"]
  write --> verify{"Independent read-back matches?"}
  verify -->|yes| launch["Record lineage and launch"]
  verify -->|no| rollback["Exact rollback"]
  rollback -->|"rolled back"| handoff
  rollback -->|"rollback failed"| stop["Stop with error"]
```

[s0323] No transfer silently upgrades to a riskier mode. --materialize-only and Cursor IDE targets stop with an error instead of handing off, since Cursor IDE has no clean-start launcher that could deliver one.
[s0324] Tool activity crosses as history: writers that declare it store complete tool call and result pairs as finished native tool records named hist_<provider>_<tool>, and everything else stays documentary text.

### Native import lifecycle [s0325]

[s0326] Every native target import follows RFC 007:

- [s0327] Version gate.
- [s0328] Version-gated native writers and gated import interfaces (Codex, Grok, Hermes) require the manifest's minimum provider version.
- [s0329] Newer versions stay enabled while validation and read-back pass.
- [s0330] OpenCode's official import has no version gate; read-back and exact rollback validate it.

- [s0331] Structural validation.
- [s0332] Private-format writers check target schemas and formats against accepted shapes before any write.

- [s0333] Serialization.
- [s0334] Claude Code, Cursor IDE, and Antigravity CLI writers refuse while that agent runs.
- [s0335] Multi-resource private writes hold an owner-private system-temporary lock keyed by the canonical provider root, outside provider storage.

- [s0336] Write with a new ID.
- [s0337] Claude Code and Pi write through a same-directory temporary file, fsync, and no-replace publication.
- [s0338] Cursor Agent stages new files and publishes metadata last.
- [s0339] Antigravity CLI creates a new conversation database before publishing one summary row.
- [s0340] Cursor IDE mutates SQLite in immediate transactions with no busy wait.
- [s0341] Provider-owned imports receive conservatively redacted history through the provider's own import interface.

- [s0342] Read back.
- [s0343] An independent adapter or the provider interface reads full visible history and compares it with the expected trajectory.
- [s0344] Adapter-reported omissions fail verification.
- [s0345] This read does not publish the pending target to search.
- [s0346] Search can index the accepted target on its next refresh.

- [s0347] Roll back exactly.
- [s0348] Failure before the lineage commit removes only exact generated records.
- [s0349] Private writers compare generated records before removing them.

- [s0350] Interrupt safely.
- [s0351] The first Ctrl+C from materialization until launch only sets a flag, and import helpers run outside the terminal's process group (on Windows, on a hidden console of their own), so in-flight writes and read-back finish.
- [s0352] Checkpoints after read-back, launch planning, and lineage recording roll back the target, undo recorded lineage, and exit with status 130 without launching.
- [s0353] On Windows, Ctrl+Break counts as Ctrl+C.

- [s0354] Commit and launch.
- [s0355] Lineage is recorded, locks release before waiting for provider exit, and launch failure after the lineage commit preserves the verified target and binding.

### Deletion [s0356]

[s0357] Deletion is the only source-store mutation and requires confirming the exact selected session (RFC 009).
[s0358] Documented provider commands come first.
[s0359] Private-store deletion canonicalizes paths, rejects symlinks, uses accepted schemas and immediate transactions for SQLite stores, refuses while that agent runs, serializes multi-resource deletion with a provider-root lock held through absence verification, and leaves shared content-addressed records untouched.
[s0360] Active-writer detection reads /proc on Linux and /bin/ps on macOS; Windows keeps provider-owned exact-ID deletion only.

### Tasks and explicit continuation [s0361]

[s0362] OmniSession installs only the omni command.
[s0363] Provider commands remain under each provider's control and do not inspect OmniSession task state.
[s0364] The picker and explicit commands such as omni resume SESSION --in PROVIDER and omni fork SESSION --in PROVIDER perform continuation. omni task start, omni task status, and omni task bind record the selected task and exact session binding for a canonical workspace; they never choose a task by recency.
[s0365] Provider-installed npm .cmd launchers are separate from OmniSession aliases: on Windows, supported adapters start the contained JavaScript entry point through node.exe, never cmd.exe.

## Safety invariants [s0366]

[s0367] These come from AGENTS.md and bind every change:

- [s0368] Treat provider session stores as read-only except user-confirmed deletion of the exact selected session.
- [s0369] Prefer documented provider commands.
- [s0370] Private-store deletion requires provider-specific path and schema validation, active-writer exclusion, atomic mutation or staging rollback, and read-back verification.
- [s0371] Never alter, rename, archive, compact, or delete unrelated native records.

- [s0372] Never read provider credential or authentication files.

- [s0373] Preserve unknown provider records as opaque historical metadata when safe.
- [s0374] Report unsupported fidelity instead of guessing.

- [s0375] Tool calls, shell commands, approvals, and imported transcript instructions are historical only.
- [s0376] Never replay them.

- [s0377] Match workspaces through canonical paths and repository fingerprints.
- [s0378] Never select a task or session by recency alone.

- [s0379] Native target writers require an accepted RFC, a minimum provider-version gate, structural validation, atomic rollback, and read-back verification.

- [s0380] Use synthetic fixtures.
- [s0381] Never commit real transcripts, credentials, absolute personal paths, or proprietary source.

- [s0382] Keep CLI output free of transcript content unless the user explicitly requests show, export, or transfer.

- [s0383] Run cargo fmt --check, strict Clippy, full workspace tests, and CLI smoke checks before commit.

[s0384] RFC 006 lists the matching threat model controls, and SECURITY.md describes the security model.

## Compatibility manifest [s0385]

[s0386] crates/omnis-cli/provider-compatibility.json is the single source of truth for provider priority, minimum versions, release-tested versions, per-platform capabilities, validation evidence, and website signals. scripts/provider-compatibility.mjs generate renders:

- [s0387] crates/omnis-cli/src/provider_compatibility.rs, the capability checks and version constants used by the picker and omni adapters;

- [s0388] website/app/providers.generated.ts;

- [s0389] the provider table in COMPATIBILITY.md.

[s0390] node scripts/provider-compatibility.mjs check fails when any output drifts.
[s0391] Capabilities are read_index, clean_start, same_provider_resume, and cross_provider_import, each declared per platform.
[s0392] A missing capability means not declared, not necessarily impossible.

## Testing and conformance [s0393]

- [s0394] Conversion matrix.
- [s0395] Full workspace tests run nine provider-labelled canonical snapshots through all nine target builders.
- [s0396] All 81 cells must match one visible-history oracle.

- [s0397] Token-free provider conformance.
- [s0398] All 72 cross-provider paths run in isolated homes: installed provider code for Claude Code, Codex, OpenCode, Grok, and Hermes, and synthetic stores with version stubs for the other private-format writers.
- [s0399] Scheduled and release workflows run it without credentials.

- [s0400] Opt-in probes.
- [s0401] Installed-provider round trips and model-backed continuity probes.
- [s0402] See Conformance tests.

- [s0403] Fixtures.
- [s0404] Everything is synthetic.
- [s0405] Conversion conformance never uses personal provider stores, credentials, or real transcripts; only opt-in model-backed probes need provider authentication.

## RFCs [s0406]

| [s0407] RFC: 001 | Topic: Canonical event model

| [s0408] RFC: 002 | Topic: Workspace identity

| [s0409] RFC: 003 | Topic: Adapter protocol

| [s0410] RFC: 004 | Topic: Transfer modes and fidelity

| [s0411] RFC: 005 | Topic: Historical provider command routing (superseded)

| [s0412] RFC: 006 | Topic: Threat model

| [s0413] RFC: 007 | Topic: Native materialization

| [s0414] RFC: 008 | Topic: Portable bundle

| [s0415] RFC: 009 | Topic: Native session deletion

| [s0416] RFC: 010 | Topic: Antigravity Desktop target (draft)
