# Confirmatory test of the final design

This file was committed and pushed before any question, brief, or answer of this test existed. The skill and the tool are frozen at commit `4b0a416`.

## Why a new test

The earlier follow-up ([RESULTS.md](RESULTS.md), [PREREGISTRATION.md](PREREGISTRATION.md)) supported "draft first, then prove", but it has four weaknesses:

1. It used the documents that informed the design.
2. Its briefs were 2% to 10% longer than one-shot.
3. The auditor saw one-shot and the repaired brief side by side. Each repair showed the auditor where the other brief was weak, so the count for one-shot is probably too high.
4. It had no baseline that spends more effort without the tool, and no measure of how many errors the auditor can find.

## Documents

Rule: public documents of the maintainer that no earlier step used. One architecture document, one measurement report, and one illustrated lesson.

| ID | Document | Words of prose | Figures | Limit |
|---|---|---|---|---|
| d | kevala `docs/architecture.md`, Apache-2.0 | 2,494 | 0 | 500 |
| e | ivygrep `docs/benchmarks/opportunity-ab-2026-07-24.md`, MIT | 914, most of it in tables | 0 | 380 |
| f | LeetLLM lesson [experiment design and A/B testing](https://leetllm.com/learn/experiment-design-ab-testing), MIT | 2,323 | 6 | 470 |

## Arms

- **N**: no text. The floor.
- **O**: one-shot. A plain request for the best brief within the limit.
- **R**: one-shot and self-review. The writer of O reads the source again, checks each sentence, and repairs its own brief, without the tool.
- **D**: the skill. It starts from the same O draft, and it uses the ledger, the checks, `todo`, independent verification, and one repair round.
- **F**: the full source. The ceiling.

R and D must not be longer than O by more than 3%, measured by one script for all arms. The recall questions of D are removed before anyone reads it.

Each writer, reader, grader, planter, and auditor is a fresh `melba-lune` agent that does not see the other roles.

## Measures

1. **Answers.** 30 questions for each document, written from the full source before any brief exists, graded blind. Each reader gets a different arm for each document.
2. **Errors.** Each auditor gets one version of each document, never two. Two auditors judge each version. A sentence counts as an error when at least one auditor marks it SCOPE or WRONG. The stricter count, with both auditors, is also reported.
3. **Sensitivity of the audit.** A planter puts 8 realistic errors into a copy of O for each document (arm **Z**). The auditors do not know. Sensitivity is the share of planted errors that an auditor marks.
4. **Cost.** Tokens.

## Claims, and what each one needs

| Claim | Needs |
|---|---|
| The skill keeps the coverage of one-shot | D - O is at least -5 points |
| The skill has fewer errors than one-shot | D has fewer errors than O on the main count, and on the stricter count D is not above O |
| The skill beats self-review | D has fewer errors than R on the main count, with coverage not more than 5 points lower |
| The error counts mean something | Mean sensitivity is at least 60% |

A claim that fails is reported as failed on the site. If D does not beat R, the site says so, and the remaining reason to use the tool is the record: quotes, write-offs, and verdicts that a reader can inspect.

## Limits that this test keeps

Three documents, one run for each cell, one model family for all roles, and model readers. It measures what a reader can answer from a brief and what is wrong in it. It does not measure human memory or speed.

All files of this test, with the questions, briefs, ledgers, answers, grades, and audits, go to `evals/confirm/`.

## Results of the confirmatory test

Added after the runs. Scores, answers, grades, audits, and briefs are in [confirm/](confirm/).

- Answers: O 75.6, R 75.6, D 75.6 of 100 (N 0.0, F 100.0). D - O = 0.0 (95% interval -3.3 to 2.8). D - R = 0.0 (-5.0 to 4.4).
- Errors, at least one auditor: O 2, R 1, D 0, in about 110 sentences for each arm. Both auditors: O 2, R 0, D 0. No auditor marked a WRONG sentence in O, R, or D.
- Sensitivity of the auditors: 46 of 48 judgments, 95.8%. Both auditors missed the same dropped bound. The auditors agreed on 99.7% of the sentences.
- Cost in agent tokens for one document: O about 25,000, R about 51,000, D about 190,000.

Claims: coverage is kept (passes). Fewer errors than one-shot (passes by the written rule). Beats self-review (passes by the written rule). The counts mean something (passes). But 2 against 0 errors is not a significant difference (Fisher exact test, p = 0.50), and 1 against 0 is not either (p = 1.0). One-shot was already clean in these documents, so this test can show that D does no harm and costs more. It cannot show that D removes errors. The next test does that.

## Second test: errors that are known to be there

Written before any run of it.

Each document has 8 planted errors in its one-shot draft (files `Z.md` and `planted.json`, published after the first audits). 24 errors in total.

- **RZ**: a fresh agent that did not write the draft reviews Z.md against the source without the tool, and repairs it.
- **DZ**: a fresh agent runs the skill from step 4 with Z.md as the draft and the same frozen tool, then independent verification and one repair round.

The same length caps as before. A blind judge, one for each document, sees both repaired briefs under neutral names and the list of planted errors with the true facts, and decides for each brief and error: REMOVED (the false content is gone) or PRESENT.

Claim: the skill beats self-review at fixing known errors if DZ removes at least 10 points more of the 24 than RZ. If RZ is equal or better, the site says so, and the tool is offered as a record, not as a better editor.

## Results of the second test

Added after the runs. Files: `RZ/`, `DZ/`, `judge.json`, and `judge-key.json` in [confirm/](confirm/).

- **RZ removed 24 of 24 planted errors. DZ removed 24 of 24.** The blind judge found no false content left in any brief.
- Independent verification of the skill's repaired briefs: no UNSUPPORTED sentence. Two SCOPE findings in f went to the repair round. The first version of this page said that all repaired briefs passed. That was wrong: the repair of f changed 8 sentences that nobody had checked, and the final check of the tool failed. An independent agent checked the 8 after the judge had run, and all are SUPPORTED. The judge read the final text, so the count of 24 does not change.

Claim: the skill beats self-review at fixing known errors (fails). A fresh reviewer that reads the whole source did as well, for about a quarter of the cost. The earlier test says the same thing: at equal length, self-review was not worse on coverage, and its error counts are not distinguishable from the skill's.

## What both tests show, and what they do not

- The skill keeps the coverage of one-shot, and it neither adds nor leaves errors that the auditors find.
- It does not beat a fresh, careful reviewer at finding errors. A reader that only wants a correct brief can ask a fresh agent to review it.
- What it adds is a record that a person can check: the quotes behind each sentence, a verdict for each sentence, and the list of what was left out.
- All roles are one model family. Auditors found 96% of planted errors, but they cannot find errors that they share with the writer.
- The documents are three public English technical texts of up to 2,500 words. Nothing here covers books, other languages, or what people remember.

## Deviations

- **Self-review arm (R).** The writer used inline Python for one trim, although only `count.py` was allowed. It made the last edits of e after f. To fit the limits it cut some correct material. It listed limits that R still left out.
- **Unit types.** To clear warnings, the D writers changed units from evidence to claim: 16 units in e and 1 in d. The skill says not to do that. The verdicts of the checker do not depend on the type.
- **Images.** In f, the checker read some sentences before it opened their images, because both are in one file. The skill asks for images first.
- **Second test.** The re-check of f above was not in the plan.
- **Graders' notes.** The grader listed keys that were ambiguous, and how each was graded, in its report. No zero was marked as a wrong answer.
- **Length.** R and D were up to 3% longer than O, as planned: 513, 390, and 473 words against 499, 379, and 460.
