# The fast default, one run

This is one run on one set, not a preregistered test. It shows the order of magnitude, and where a fast brief goes wrong.

**Source.** Six public technical documents of one open-source project, 7,489 words, 2 figures. **Model.** One model family for writing and for judging.

| | Fast default | Full proof |
|---|---|---|
| What the agent loads | 560 words of instructions | about 3,900 words |
| What the agent writes | the brief | the brief and a ledger that is 7 to 19 times as long |
| Second reader | none | one, in four rounds, about 173,000 tokens |
| Capture of four other pages with 15 images | 8 seconds | 184 seconds with two OCR engines, before this version |
| Whole task | 5.7 minutes and 82,000 tokens in one agent, with two captures repeated because the site was down | not measured in one agent |

Two readers and an editor did the same set in 3.6 minutes and about 147,000 tokens: 40 seconds and 42,000 tokens for each reader, at the same time, and then 3 minutes and 63,000 tokens for the editor. So one agent is cheaper for a set of this size, and the tool suggests readers only for larger ones.

**Quality.** An independent reader judged the 90 statements of the fast brief one time, after the run:

| Verdict | Statements |
|---|---|
| Supported by the quotes | 77 |
| Right, but the proof is in the sentence next to the quote | 7 |
| Broader than the source | 5 |
| Not supported by its citation | 1 |

The reader said that 1 of the 90 would mislead a person in practice. It said "a missing option" where the source says that the group named by the option does not exist. The script checks did not see it. The check by a second reader cost 90,000 tokens, about as much as the brief, and 3 minutes.

After this run, a quote that starts with "It" or "This option" also shows the sentence before it, and a quote names its section. Both are free, and they are aimed at the 7 statements in the second row. They were not measured again.

**What this does not show.** One set, one writer, no people, no comparison of coverage, and no measurement of a large set.
