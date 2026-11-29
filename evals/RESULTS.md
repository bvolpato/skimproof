# Results

The plan, its rules, and the deviations are in [PREREGISTRATION.md](PREREGISTRATION.md). Runs: 2026-11-28, all with `melba-lune` subagents. Two documents are private pilots. Document c is the public [omnisession ARCHITECTURE.md](https://github.com/bvolpato/omnisession/blob/main/docs/ARCHITECTURE.md).

## Step 1: a ledger first loses coverage

Each arm had a word limit of 330, 900, and 900 for a, b, and c. One shared counter measured all arms. 90 questions, 30 for each document, graded blind. Errors come from a blind audit of each brief sentence against the full source.

| Arm | Answers, 0-100 | Limits | Figures | Errors for 100 sentences |
|---|---|---|---|---|
| N: no text | 0.0 | 0.0 | 0.0 | - |
| O: plain one-shot | 77.2 | 88.9 | 66.7 | 4.7 |
| W: one-shot with the writing rules | 64.4 | 83.3 | 33.3 | 2.1 |
| L: ledger first, then brief | 55.6 | 63.9 | 50.0 | 0.0 |
| F: full source | 100.0 | 100.0 | 100.0 | - |

L - O = -21.7 points (95% bootstrap interval over questions: -31.7 to -12.8). L was also below W by 8.9 points (-17.8 to -0.6). L had no error that the auditor found.

The rule in the plan required L to stay within 5 points of the better of O and W. It did not. The plan said that the default then becomes W with the checker. W also lost to O, by 12.8 points, so that default was not a good one.

Why, as far as the data shows: O packs many facts into short bullets. L and W spent words on connected prose, on keeping each `must` unit, on background, and on pointers. Model readers do not lose anything from dense text. People may. This test cannot show that.

## Follow-up: draft first, then prove

Arm D took the O drafts as fixed content. The skill anchored each sentence, ran the checks, listed the uncovered source sentences by risk, and repaired. An independent agent verified each sentence, and one repair round followed. Two fresh readers read both arms, graded blind in one sheet.

| Arm | Answers, 0-100 | Limits | Errors for 100 sentences |
|---|---|---|---|
| O | 76.7 | 88.9 | 13.7 (24 scope, 2 wrong) |
| D | 76.7 | 91.7 | 0.0 |

D - O = 0.0 points (-2.2 to 2.2). The two arms were at the same limit, but D was 10%, 6%, and 2% longer than O. This follow-up is exploratory. It used the same three documents. The question writers and the two readers did not see any brief of D. The rule set before the test made D the default.

The auditor of the follow-up counted more errors in O than the auditor of step 1 did (13.7 against 4.7 for 100 sentences). Compare errors only within one audit. The error counts come from agents in the same model family as the writer and the checker, so they can share blind spots.

## What this can and cannot show

- It rejected a plausible design (ledger first) with a clear margin.
- It supports draft-first as better than one-shot on errors at the same coverage, on three documents.
- It says nothing about what people remember, how fast they read, or whether they like the result.
- One model family, one run for each cell. Two documents informed the design.

## Cost in tokens

| Part | Tokens for one document |
|---|---|
| One-shot draft (O) | about 45,000 |
| Ledger-first writing (L) | 130,000 to 160,000 |
| Draft-first writing (D) | 150,000 to 210,000 |
| Independent verification | 45,000 to 80,000 |

A future version can make the proof cheaper. Today it costs about 5 times one-shot.
