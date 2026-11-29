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
