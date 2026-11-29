# Writing the brief

## Format

One sentence on each line, with its unit IDs at the end. Figures are on their own line. A code example is a fence with its unit on the fence. `##` starts a section, and `###` starts a topic in it. A line that starts with `- ` is a list item.

When the facts are a grid, use a table. Each row is one statement, with its unit IDs after the last cell. The checks and the independent reader read a row as "Header: cell; Header: cell".

```markdown
| Release | Questions | Status |
|---|---|---|
| spring-01 | 1,200 | Published, no test split | [u12]
| spring-02 | 3,400 | Published | [u13 u14]
```

````markdown
# Title
## Answer
Median delay fell from 48 to 9 minutes in a 12-week trial of one harbor. [u01 u04]
## How it works
...
![The outer zone started slowest and gained most](f03)
## Use it
Load the simulator with your own tide table first. [u11]
```sh [u12]
lantern sim --tide mytable.csv
```
## Limits
...
## Read the source for
The per-zone method and the failure in week 7 need the full text. [u14]
## Check yourself
- What was not tested? => Storm surge. [u09]
````

Leave out a section that has nothing in it.

## Content

- Start with `## Answer`: the result, its size, and the limit that most changes it.
- Spend the budget on facts. In step 1, a dense one-pass brief covered 13 points more than a brief that followed more style rules at the same length. Bullets and short sentences are fine.
- Put a limit in the same section as the claim that it limits.
- A brief over about 1,200 words needs categories: 4 to 10 `##` sections that name what the reader looks for, such as "Status", "How data is made", "Rules", or "Open decisions". Use `###` only when a section has two or more topics. Do not use a heading for one sentence.
- For several documents, order the sections by the questions of the reader, not by document. Name a document only when the reader needs to know which one says it.
- Put a figure next to the sentence that uses it. In the brackets, say what to see.
- For a procedure, command, API, or configuration, keep one exact example from the source, for experts also.
- If the source does not answer an obvious question of the reader, say that the source does not say. Use a unit for what it does say.
- Use `## Read the source for` to name the parts where this brief is not enough.
- If you do not know that the reader knows the background, add a closed `## Background` section when the budget allows.
- Put the few words that would change a decision in `**bold**`: a size, a limit, or a rule. Use at most one phrase in a sentence, and under 15% of all words. If much is bold, nothing stands out.
- Use `code` marks for commands and identifiers. Bold and code are layout, so they do not make a verdict invalid.
- End with 3 to 5 recall questions for a later day, about main points and limits. Give each answer its unit.
- Keep the source open while you prove the draft. Do not add facts without a unit.

## Readable style

Use this style when the reader will study the brief or is new to the topic. Connected prose with headings helps people remember, also experts, but it spends words that a dense brief uses for facts.

- Write full, connected sentences. Keep because, so, unlike, only if, and then.
- Name each entity before you use it. Use one name for one thing.
- Use headings and topic sentences that carry content.
- Do not use bold first letters.

## Scope

These four changes are the usual ways a correct sentence becomes a broader one. Check each sentence for them.

| Keep | Example of drift |
|---|---|
| Tense | "reduced delay in the trial" becomes "reduces delay" |
| Quantity | "in most weeks" becomes "in all weeks" |
| Population | "36 buoys in one harbor" becomes "harbors" |
| Force | "we envision" becomes "teams should" |

Keep bounds on numbers: at least, up to, nearly, about, so far. Do not round a bounded number. Do not add a reason that the source does not give.

## Length and density

Default budget: 20% of the source words, from 150 to 900 words, or to 1,500 words for several documents. For a set of more than 30,000 words, use 4% to 6% and tell the user the reading time. Prose and code count. Figures, headings, and recall questions do not. Use most of the budget. If the `must` units do not fit, raise the budget and tell the user. Do not pack them into fewer sentences. Aim for one or two units in each sentence and under 30 words.
