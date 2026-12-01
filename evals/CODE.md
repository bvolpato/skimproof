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

## Calls

A call counts as proved if an import, a path, or a known type names its target. Each proved call was compared with the definition that a compiler, a type checker, or jedi finds. No code of these projects ran.

| Language | Project | Checked with | Same | Different | Not decided |
|---|---|---|---|---|---|
| Go | cli | go/types | 7,782 | 0 | 673 |
| Go | chaos-mesh | go/types | 2,154 | 0 | 193 |
| Go | substrait-go | go/types | 953 | 0 | 742 |
| TypeScript | mermaid | TypeScript compiler | 7,189 | 2 | 409 |
| TypeScript | copy-as-markdown | TypeScript compiler | 5,084 | 0 | 0 |
| C, C++ | llama.cpp, 132 files | clang | 10,386 | 2 | 7,881 |
| Python | badstate, 1,000 calls | jedi | 1,000 | 0 | 0 |
| Python | SGLang, 1,000 calls | jedi | 541 | 0 | 459 |
| Python | SkyRL, 1,000 calls | jedi | 935 | 0 | 65 |
| Python | TorchTitan, 1,000 calls | jedi | 978 | 3 | 19 |

The two in mermaid are the signature and the body of one function. The two in llama.cpp are a function that the project defines only for some processors. In the three of TorchTitan, the code shows that jedi is wrong. Not decided means that the checker did not read the file, or does not know the target, or that the target is a macro or a type.

A proof is not complete. Of the calls that the Go type checker knows in these projects, 68% to 83% were proved. Of those that TypeScript knows, 89% to 98% were. Calls that only fit by name were wrong in 2 of 1,342 in Go, and in 83 of 154 in mermaid. So the picture counts only proved calls, and a flow labels the others.

Java, Kotlin, Scala, C#, Swift, Ruby, PHP, shell, Zig, and Rust have no such check here. They have tests with small projects in which a match by name is wrong. Of 66 proved calls in Calcite (Java), iTerm2 (Swift), and Homebrew (Ruby) that were read by eye, one was wrong, and its cause is gone: a function of the project that is one more overload of a function of the standard library.

An agent that saw only the change reviewed each version. The first review found types of a library with a name that the repository has too, names that two imports bind, parameters that shadow a function, and calls through an interface. The second one found 23 ways in which a proof in the new languages was wrong, such as nested types with one name, overloads, names that a pattern binds, unknown base classes, and namespaces. All of these are name matches or nothing now, and the cases are in `tests/traps.txt`. The numbers here are from after that.

## The second layout of the page

Three critics, who wrote their questions from the code before they opened a page, found what pages of the first layout miss: the rules that a first change can break, complete recipes for a change, and the words of a project. They also found where statements were wrong: a comment or a document that the code no longer follows, a condition that was dropped, and a list that stops half way. So the documents for contributors are read first, the outline names the steps of each flow, the page has the words, the rules, and a recipe with an example, and `build` sends doubtful statements back to the code.

A blind grader gave points to the old and to the new page for the same questions as above, directly from the text and with neutral names. This is another measure than the answers of readers, so compare inside a row. The task changed between the runs, and each run is one page. All runs are here, in order.

| Repository | Old page | New page, first task | Later tasks | Last task |
|---|---|---|---|---|
| badstate | 81% | 86% | not run | not run |
| omnisession | 76% to 78% | 71% | 69%, 67% | 77% |
| ivygrep | 68% to 70% | 62% | 62% | 60% |

**On these questions, the new layout is not better.** One repository gained 5 points, one is equal in its best run and lower in three others, and one lost 6 to 8 points in all three runs. The range of the old page is one text that was graded several times, so the grader moves by 2 points. How much two runs of the same task differ was not measured, because the task changed each time. So no cause is known for the difference between 67% and 77%.

Two things favor the old pages. The first task was changed after its scores on the questions of badstate and ivygrep, and the old page of ivygrep was repaired after a second reader. Also, these questions ask where code is and how it works, and few ask about rules. But the loss on ivygrep is in details that the old page has, such as the fields of an options type and the cap of a boost. It is not explained away.

The critics wrote other questions for other repositories, and the new pages did better on those. The layout was designed with the results of these same questions, so this is not held out, and the scores are not reported. It shows that the pages now have what the critics missed. It does not show that a page of a new repository is better.

**A reader that opens the code** took the 45 most doubtful statements of one page of a public repository. It found 13 that were wrong, misleading, or incomplete. The agent that wrote the page opened the code and agreed with all of them. That agent is not independent of the reader, because both are one model family. So expect such statements on a page that nobody checked. The task is `check.task.md`, and it costs 300,000 to 500,000 tokens.

An agent still opens more code than its task allows, and one page costs 360,000 to 600,000 tokens.

## Ranking, cost, and limits

**Ranking.** With 24 of the 61 core files of ivygrep as a key, chosen from its architecture document, plain PageRank found 11 in its first 24, PageRank with edges in both directions 17, and recent changes or file size 18. Chance is about 9. The map joins four orders, and the agent decides.

**Cost.** One page took 290,000 to 540,000 tokens of context and 6 to 12 minutes. The second reader of ivygrep cost about as much again. Capture took 5 to 17 seconds for these repositories, and 45 seconds for a Java project with 2.2 million lines. The index of SGLang, with 280,000 calls in Python, took 67 seconds.

**Versions.** The pages that were scored were made before the last review. The last checks refuse 2 lines of the page of badstate and 2 lines of the page of omnisession, and no line of the page of ivygrep.

**What this does not show.** No people, one model family, three repositories of one author, and one run for most cells. A closed-book score says what a page holds, and not how fast a person works. The questions of one repository are harder than those of another, so compare inside a row. Other repositories that are not public were used to find faults, and they are not reported.
