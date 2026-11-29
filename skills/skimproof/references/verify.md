# A second reader

Use it only when the user asks for it, to evaluate quality or before a decision with much at stake. It costs about as much as the brief.

1. Each `build` with no errors writes the tasks: `$B/verify.d/01.md`, and more for a large brief. Each one has its instructions, the statements, and their quotes.
2. Start one fresh agent for each file, with the prompt "Follow <path>" and nothing else. Do not tell it what the source says or which statements you doubt. If you can choose, use a model from a different family, or else a different model. If you cannot start an agent, tell the user that no second reader checked the brief.
3. Run `"$SK" build "$B"`. It prints what did not pass, and the page shows each verdict. Exit code 1 with a page means that verdicts are missing or negative.
4. The agent that wrote the brief repairs it. If you cannot continue that agent, start one, or do it yourself. The prompt: "Run `<SK> build <B>`. In `<B>/brief.md`, repair each `unsupported` and `scope` line, and add the number that a `neighbor` line needs. The sentences are in `<B>/read.md`. Build again until there is a page."
5. That build prints the tasks for the statements that changed. Do steps 2 and 3 for them. Stop after three rounds. If a statement still fails, remove it or report it.

A pass is evidence, not proof. Good checkers still make balanced errors of about 25% on public benchmarks, and a citation that exists is not a citation that supports.
