# A second reader

Use it only when the user asks for it, to evaluate quality or before a decision with much at stake. It costs about as much as the brief.

There are two for a repository (with a version after 0.9.0, which writes `check.task.md`). The reader of the steps below sees only a statement and its cited lines, so it finds what the lines do not show. The reader of the code opens the repository, so it finds what the rest of the code makes false. For a repository, start with the second one:

1. If the user permits a second reader, start a fresh agent with “Follow $B/check.task.md”. The reader first records the essential behavior from the repository. It then compares the draft and checks up to 45 statements. If you review your own draft, call it a self-review.
2. Run `"$SK" build "$B"`. It lists what is `wrong`, `misleading`, or `incomplete`, and the facts that the reader misses.
3. Give the list to the agent that wrote the page. If you cannot continue that agent, start one, or do it yourself. The prompt: "Run `<SK> build <B>`. For each `refuted` line, open the code first, because the reader can be wrong. If it is right, correct the statement in `<B>/brief.md` and cite the code that shows it, or cut it. For each `missing` fact, open its place too. If it is right, put it on the page in the place of a statement that is worth less, so that the page does not grow. Build again until there are no errors." The page says what was looked at.

## The reader of the citations

1. Each `build` with no errors writes the tasks: `$B/verify.d/01.md`, and more for a large brief. Each one has its instructions, the statements, and their quotes.
2. Start one fresh agent for each file, with the prompt "Follow <path>" and nothing else. Do not tell it what the source says or which statements you doubt. If you can choose, use a model from a different family, or else a different model. If you cannot start an agent, tell the user that no second reader checked the brief.
3. Run `"$SK" build "$B"`. It prints what did not pass, and the page shows each verdict. Exit code 1 with a page means that verdicts are missing or negative.
4. The agent that wrote the brief repairs it. If you cannot continue that agent, start one, or do it yourself. The prompt: "Run `<SK> build <B>`. In `<B>/brief.md`, repair each `unsupported` and `scope` line, and add the number that a `neighbor` line needs. The sentences are in `<B>/read.md`. Build again until there is a page."
5. That build prints the tasks for the statements that changed. Do steps 2 and 3 for them. Stop after three rounds. If a statement still fails, remove it or report it.

A passing check only applies to the statements and evidence that the reader saw. If a repair changes either, check the new wording before claiming a pass. Evidence can support an individual fact while the explanation still leaves out an important condition.
