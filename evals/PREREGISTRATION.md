# Step 1: does the ledger help?

This file was written before any brief or question was written. Date: 2026-11-28.

## Question

At equal length, does the ledger pipeline give a reader more correct answers, or fewer wrong ones, than a one-shot brief?

## Documents

| ID | Kind | Words | Figures | Budget |
|---|---|---|---|---|
| a | Technical article, private pilot | about 1,690 | 8, some animated | 330 |
| b | Technical article, private pilot | about 5,180 | 12, most animated | 900 |
| c | [omnisession ARCHITECTURE.md](https://github.com/bvolpato/omnisession/blob/main/docs/ARCHITECTURE.md), public | about 6,190 | 0 | 900 |

Contents of the private pilots are not in this repository.

## Arms

- **N**: no text. The floor.
- **O**: one-shot. The writer gets the source, the figures, the budget, and a plain request for the best brief.
- **W**: one-shot with `references/writing.md` and `references/figures.md`. No ledger and no checks.
- **L**: the full skill: ledger, checks, independent verification, repair.
- **F**: the full source. The ceiling.

Each writer, reader, grader, and auditor is a fresh `melba-lune` agent with no view of the conversation or of the other arms.

## Measures

1. **Answers.** For each document an independent agent writes 30 short-answer questions from the full source before any brief exists: main point, mechanism, number or condition, limit, and figure (or relation if there are no figures), 6 of each. Readers answer from one text only, and they say NOT IN TEXT if it is not there. A grader that does not know the arm scores 1, 0.5, or 0.
2. **Errors.** An auditor that does not know the arm judges each brief sentence against the full source: supported, scope drift, or unsupported.
3. **Cost.** Tokens and words.

There is no pairwise preference vote. Published work shows that judges prefer model-styled text and longer text.

## Expectations

Published results predict a small gain or none in total coverage, and a larger gain in traceable limits and fewer scope errors. One study predicts a loss if the writer sees extracts only, so the L writer keeps the source open.

## Decision rule

Keep the ledger as the default if its total answer score is not more than 5 points below the best of O and W, and at least one of these is true:

- It has fewer scope and unsupported errors per 100 sentences than both O and W.
- It is at least 10 points better than both on limit questions.

If not, the default becomes W plus the checker, and the ledger becomes an option.

## Known weaknesses

One run for each cell, three documents, one model family for all roles, and model readers instead of people. The result can reject a bad design. It cannot prove that people read better.

## Deviations

Recorded before any reader or grader ran.

- **Question order.** The plan said that all questions come before any brief. The question writers and the O writer ran at the same time. For a, the O brief was saved at 18:33:54 and the questions at 18:35:33. For b, the O brief was saved at 18:34:42, before the questions. For c, the questions were saved 9 seconds before the O brief. The question writers were told to read only the source and its figures. No question writer opened an O brief. The W and L writers start only after all three question files exist.
- **Pilot a.** A prototype brief and ledger of document a existed before this file. The L writer for a does not see them, but documents a and b informed the tool design. Document c is the only one that did not inform the design.
- **Arm W** was added to this file before any brief existed. It was not in the first plan.
- **Length.** The budget check counted prose sentences and not code fences, so the first L briefs were longer than the other arms: 366 words on a, against 300 for O and 320 for W, and 1,040 on c, against 905 and 921. This was found before any reader ran. The L writers then trimmed both briefs, and one script counts all arms in the same way: all words except figure lines, headings, citations, and recall questions. The limits are 330, 920, and 920 words.

# Follow-up: draft first, then prove

Written after step 1 failed the ledger rule and before any D answer or audit existed.

Step 1 rejected the ledger as the default. Arm **D** uses the one-shot drafts of arm O as fixed content. The skill then anchors each sentence, runs the checks, lists the uncovered source sentences by risk, and repairs. Independent verification and one repair round follow.

This test is exploratory. It uses the same three documents, so it can tune to them. The question writers did not see any brief of D.

- Readers: two fresh readers. One reads a:D, b:O, c:D. The other reads a:O, b:D, c:O. Both arms are graded blind in one sheet.
- Audit: one fresh auditor for each document judges O and D together, blind.
- Rule: D becomes the default if its answer score is at most 5 points below O in this run, and it has fewer scope and wrong errors per 100 sentences than O in this run. If D fails the coverage part, the skill documents both options and recommends none.
- Length, recorded before reading: by the shared counter, O has 300, 870, and 905 words and D has 330, 919, and 920. D is 10%, 6%, and 2% longer, under the same caps.
