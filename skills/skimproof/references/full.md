# Full proof

Use this only when the user asks for it, for example to publish a brief or to account for each sentence that it leaves out. It costs several times the quick way. `SK` and `B` are as in SKILL.md.

Draft first, then prove the draft: a brief built up from a ledger is more accurate but leaves out much more (see evals/RESULTS.md in the repository).

## 1. Capture

```bash
"$SK" capture "<url, file, or folder>" [more ...] -o "$B" --ocr both
```

Pass the reader’s question with `--for`. If the user requests a length, pass `--words N` or `--suggest-words`. Read the purpose and any length target in `$B/plan.json`. A value of zero means there is no word target. Skip the task for the quick way.

For several documents, give them all in one command, or give a folder. The bundle has one set of sentence IDs, and each sentence belongs to one document.

If the text comes from a fetch tool, an MCP server, or a wiki, follow [sources.md](sources.md) first. Such tools often lose images, and then the brief has no figures and nobody sees it.

If the page needs a sign-in, add `--storage-state <file>`.

If the command reports duplicated or lost text, stop and tell the user. Sentence accounting cannot see text that capture lost.

## 2. Look at the figures, then read

`$B/figures.txt` lists the images, with no text. Open each one now, before you read any text. Write `$B/blind.json` with what each figure shows. Follow [figures.md](figures.md).

Then read `$B/source.md`. It has sentence IDs, and it shows each figure in place with its text layers. If the text is cut, duplicated, or empty, stop and tell the user.

## 3. Draft

Write `$B/draft.md` from the source in one pass. Follow [writing.md](writing.md). Cover the distinct points and limits that answer the reader’s question. Add units and check the draft in the next step.

## 4. Prove the draft

Write `$B/ledger.json` so that each draft sentence rests on quotes. Follow [ledger.md](ledger.md). Then write `$B/brief.md`: the draft, one sentence on each line, with unit IDs. Add a figure entry for each figure.

```bash
"$SK" build "$B"
```

At this point `unaccounted` errors are expected, and there is no page yet. Step 5 clears them.

If the quotes do not support a draft sentence, repair the sentence. Keep its content where you can: add the bound, the condition, the scope, or the actor that the quotes state. Cut a claim only when no quote supports it.

## 5. Account for what is missing

`build` also wrote `$B/checks.md`. Its list has each source sentence that no unit and no write-off covers, with limits, qualifiers, and numbers first. For each of the top sentences, decide:

- If the reader would decide or act wrongly without it, add it to the brief.
- Otherwise write it off with a reason.

Then run `"$SK" build "$B"` again. Repair all errors. Read each warning, and repair it or leave it on purpose.

## 6. Verify with an independent reader

Follow [verify.md](verify.md). Then do one cold read: read the brief without the source. Mark a name that appears before it is introduced, a missing cause, and a jump in order. Repair them from the ledger.

## 7. Deliver

Run `"$SK" build "$B"` one last time. Give the user the path of `brief.html`, the word counts that it prints, the limits that matter, and the conflicts that you found. Say which checks did not run.

## Several documents

Write one brief, not one for each document. Follow [writing.md](writing.md), and look for these things while you read:

- A step in one document that a limit in another document changes. Put the two in one unit, with an anchor from each.
- Two documents that disagree. Use a `conflict` unit with an anchor from each.
- The same fact in two documents. Keep the more exact or the newer one, and write off the other.
- A status that is older than a page that changed later. Give the date with the status.

Give the brief categories when the documents cover different areas: `##` for a category and `###` for a topic. The page then shows a contents list.

## Large sets

For more than about 15,000 words, share the reading. Do not ask a reader for a summary: ask for a part of the ledger, so that each statement still rests on quotes.

1. Divide the documents that `capture` printed into parts by topic, about 10,000 to 20,000 words each.
2. Start one agent for each part. Give it its documents, a range of unit IDs, the reader’s purpose and steps 2 to 5 of this skill. Share any word target for the final brief. Do not assign a quota to each part. The agent reads `$B/<doc>/source.md`. It writes `$B/blind.d/<part>.json`, a draft and `$B/ledger.d/<part>.json` with `"docs": ["d1", "d2"]`. It repairs its part until `"$SK" build "$B" --part <part>` has no errors. For a part, the list from step 5 is in `$B/checks-<part>.md`.
3. Ask each reader also for a list of the facts that another document can contradict: counts, dates, names, owners, statuses. Compare the lists. Put real disagreements in `$B/ledger.json` as `conflict` units with anchors from both documents.
4. Read the most important document yourself. Write `$B/ledger.json` with the title, the reader and your own units. The tool merges it with the parts. Check which facts and figures matter to the whole answer. Record changes in the main ledger with `"override": {"tiers": {"u123": "should"}, "figure_use": {"f06": "fold"}}`. The parts stay as they are.
5. Write one brief from the drafts. Order it by the questions of the reader, and cut what repeats. Read the source again for each sentence that you change.
6. `build` writes one file in `$B/verify.d` for each 60 statements. Start one checker for each file.

## Long sources

For one long document, build the ledger one heading section at a time, with unit IDs in separate ranges. Then merge duplicate units. Merge ledgers, never summaries: do not summarize a summary. Read the source text of a section again when you write about it.

## Reader profile

Ask for, or infer, what decision or task the reading serves and what the reader knows about this topic. If the task is known, a short brief is enough. If it is not known, keep examples. Write off background as `known` only when the reader said so. If not, put it in the closed `## Background` section. Do not write off a limit, a number, or a disagreement as known.
