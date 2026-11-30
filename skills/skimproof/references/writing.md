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
- Give distinct facts the space they need. Combine repeated points and keep their citations.
- Put a limit in the same section as the claim that it limits.
- If the reader needs detail beyond the answer, group it by question under `##` headings. Use `###` for subtopics.
- For several documents, order the sections by the questions of the reader, not by document. Name a document only when the reader needs to know which one says it.
- Put a figure next to the sentence that uses it. In the brackets, say what to see.
- For a procedure, command, API, or configuration, keep one exact example from the source, for experts also.
- If the source does not answer an obvious question of the reader, say that the source does not say. Use a unit for what it does say.
- Use `## Read the source for` to name the parts where this brief is not enough.
- If the reader needs background, add a closed `## Background` section.
- Put the few words that would change a decision in `**bold**`: a size, a limit, or a rule. Use at most one phrase in a sentence, and under 15% of all words. If much is bold, nothing stands out.
- Use `code` marks for commands and identifiers. Bold and code are layout, so they do not make a verdict invalid.
- If the reader will study the material, end with recall questions about the main points and limits. Give each answer its unit.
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

By default, there is no word target. Keep what the reader acts on or decides by: how it works, rules, requirements, defaults, numbers, limits, exceptions, risks, what is not supported or still open, the evidence for a main claim, contradictions, and exact examples of the commands that matter. For details to look up, write one line that says what is there, with its units. Leave out repeats, motivation, general background, second examples, history, and credits. A narrow question or a repetitive source needs only a short answer. Keep a small fact if it changes what the reader does. Keep each `must` unit and the conditions that qualify it.

If `words` in `plan.json` is positive, use that target for the final brief. Prose, table cells and code count. Figures, headings and recall questions do not. If necessary facts exceed the target, explain why. If the user set a hard limit and the facts cannot fit, ask which topics to prioritize.
