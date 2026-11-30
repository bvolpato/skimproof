# Repositories

This is a test of pages about code, on three public repositories. It is not preregistered, and it has one model family for writing, reading, and judging. The questions were fixed before any page existed.

**Questions.** For each repository, one agent read the code and wrote 15 questions with a key of 59 or 60 points and the lines that prove each answer: 4 where, 5 what happens when, 3 state, 2 change, and 1 limit. It did not know the tool. The agents that wrote pages did not see the questions.

**Readers.** A fresh agent answered from one text only, closed book. "Exploring" is an agent that had the questions, searched the code, and was told to read about 3,000 lines. So it is an upper reference and not a reader of a text. A grader with the key scored all files, with neutral names, point by point.

| Repository | Lines of source without tests | README | Page | Exploring |
|---|---|---|---|---|
| badstate (Python, TypeScript) | 10,737 | 2% | 85% | 97% |
| ivygrep (Rust) | 84,921 | 8% | 73% | 90% |
| omnisession (Rust) | 139,959 | 7% | 85% | 92% |

All the documents of ivygrep, 18,000 words or 77 minutes of reading, gave 63%. The graders marked one answer from these pages as wrong, and the code shows that the answer is right and that the key was not complete.

The first pages of badstate (76%) and ivygrep were weak on state and limits, and the tasks were changed after that. So these two rows are not held out. The page of omnisession was made with the changed tasks, before anybody saw its score.

**The plan had five gates.** The page must find 10 of the 12 arrows in the architecture document of ivygrep if that document is hidden: it found 12. A second reader must find 95% of the arrows right: no verdict on 45 arrows refuted one. The page must be better than the README: yes. It must be within 10 points of exploring: yes for omnisession (7), and no for badstate (12) and ivygrep (17). At most 2 claims can mislead: not met before the repair below, and met after it.

## What changed the result

**One agent or a team**, on ivygrep without its architecture document:

| | Score | Tokens | Time |
|---|---|---|---|
| One agent, opens code as it likes | 68% | 569,000 | 9 minutes |
| One agent, with a reading copy from the script | 70%, 1 wrong answer | 432,000 | 9 minutes |
| Planner, three readers, editor | 77% | 1,290,000 | 17 minutes |

So one agent is the default, and `--team` is an option.

**Proof.** A second reader judged each statement of a page only by its cited lines. On the first page of ivygrep, 47 of 166 statements were supported. Many citations showed only a signature, and a table named writers and readers that its lines did not show. After that, three checks were added: a citation must show more than a signature, a name must be in the cited lines, and a small number with a unit must be there. On a new page with these rules, 121 of 172 were supported at first, 15 more by the lines next to the citation, 17 were too broad, and 19 were not shown. The agent that wrote the page repaired those lines one time. Of the 51 statements that changed, 49 were supported, and after two more citations the second reader supported 172 of 172, and all 45 arrows. A fresh page has no second reader unless you ask.

**Calls.** A call counts as proved if an import, a path, or a known type names its target. Each proved call was compared with the definition that jedi finds, for at most 1,000 calls in each project:

| Project | Same | Different | jedi does not know |
|---|---|---|---|
| badstate | 964 | 0 | 0 |
| SGLang | 541 | 0 | 459 |
| SkyRL | 914 | 1 | 85 |
| TorchTitan | 985 | 0 | 15 |

Calls that only fit by name were wrong in 9 of the 118 that jedi could decide, and it could not decide 122 more. So the picture uses only proved calls, and a flow labels the others. 104 proved calls in Rust, TypeScript, and Go were read by eye, and all looked right. An agent that saw only the change found more: types of a library with a name that the repository has too, names that two imports bind, parameters that shadow a function, and calls through an interface were called proved. They are not any more, and the numbers here are from after that.

**Ranking.** With 24 of the 61 core files of ivygrep as a key, chosen from its architecture document, plain PageRank found 11 in its first 24, PageRank with edges in both directions 17, and recent changes or file size 18. Chance is about 9. The map joins four orders, and the agent decides.

**Cost.** One page took 290,000 to 540,000 tokens of context and 6 to 12 minutes. The second reader of ivygrep cost about as much again. Capture took 5 to 17 seconds for these repositories, and 45 seconds for a Java project with 2.2 million lines.

**Versions.** The pages that were scored were made before the last review. The last checks refuse 2 lines of the page of badstate and 2 lines of the page of omnisession, and no line of the page of ivygrep.

**What this does not show.** No people, one model family, three repositories of one author, and one run for most cells. A closed-book score says what a page holds, and not how fast a person works. The questions of one repository are harder than those of another, so compare inside a row. Other repositories that are not public were used to find faults, and they are not reported.
