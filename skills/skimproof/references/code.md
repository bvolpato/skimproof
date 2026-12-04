# A repository or a folder of code

Use `capture` with a code folder or repository URL, including `/tree/branch/folder`. The page introduces the project, explains a common operation and connects it to the implementation. A contributor can then follow the detailed flows, look up state or find where to make a change. Most pages take 10 to 15 minutes. The largest can take 20 to 27 minutes. Capture does not run the repository’s code.

```bash
"$SK" capture ~/work/project -o "$B"                # one agent
"$SK" capture ~/work/project -o "$B" --team         # more depth, two to three times the tokens
"$SK" capture ~/work/monorepo/services/api -o "$B"  # a part of a large repository
```

| Option | Use |
|---|---|
| `--for "<who, what for>"` | Another reader than a new contributor, for example "an operator on call" |
| `--words N` | Another length. Without it, the size of the code sets 1,100 to 3,600 words, and up to 6,400 for the largest |
| `--team` | A planner, three readers at the same time, and an editor. Only if the user asks for depth |
| `--docs` | Only the documents of the folder |
| `--no-snippets` | The page links to lines and has no code in it. For private code that people outside must not see |

## What a script does, and what an agent does

1. **Script.** `capture` reads the committed files, and not what is changed in the folder. It sorts them into source, tests, generated, and vendored code, parses the source, and writes `map.md` (what is central, where it starts, what calls what), `files.txt` (what each file says about itself), `symbols.txt`, `calls.txt`, and `trees.txt` (what each function calls, to a depth of two). It chooses the documents to read, up to 25,000 words: what explains the project first, then the rules for a change (AGENTS.md, CONTRIBUTING.md, development guides, and the notes of the central folders), then the rest. Of a long one it takes the start of each section.
2. **Agent.** It writes `outline.json`: the parts, the flows with a line in each function that they go through, and what is set aside. `build` checks that each source file has a place, and writes `focus.md`: those functions with what they call, and the central ones of each part.
3. **Agent.** In the single-agent file workflow after 0.9.0, write questions and cited facts in `notes.md`. Run `build` to check their locations. Use the facts to write a connected explanation in `brief.md`. Show what happens with a concrete input and what changes when a condition differs. Compare the explanation with the notes. A shared citation does not establish that the page explains the same fact.
4. **Script.** `build` checks each citation and each arrow, draws the picture from the calls that it counted, and writes `brief.html`.

The initial reading copies are samples. A missing call or document may still be in `code/`. Check the entry point, the branch that controls the result and a test of that behavior. Look for rules in the affected directory. If evidence is unavailable, state the limit. With `--team`, follow the printed assignments within the user’s delegation limits.

## How the checks treat code

- A citation is `[src/a.rs:10-24]`. The lines must exist. A name in code marks must exist in the repository, and a number must be in the lines.
- A step of a flow is ``1. CLI `run` -> Search `query`: what happens. [src/cli.rs:120 -> src/search.rs:14]``. The call line must be inside the first function, and must name the second one or be a proved call to it.
- **Proved** means the parser resolved a target from syntax. It does not confirm that the branch runs, which implementation runs at runtime or what the call does. **Name match** means the target is uncertain. **Inferred** (`~>`) marks a connection such as delivery across a queue. Verify both ends and explain what connects them.
- The picture counts proved calls. It has the links of the flows first, and then the strongest, and the table below it has all. A dashed line is a step of a flow that the syntax does not prove. A part that most others call has their number in its box.
- An inherited method is proved if each type on the way is of this repository, and a method of a mixin if each class that joins it has the same one.
- Vendored code is listed with its version and who imports it, and nobody reads it. `.gitattributes` (`linguist-vendored`, `linguist-generated`) decides if it says something. Submodules, generated code, and JavaScript that is compiled from TypeScript are set apart too.
- A notebook is a document: its text and its code, without outputs.
- The value of a constant in the cited lines goes with the proof, and so does the line in which a name gets the function that a step reaches.
- Warnings that the agent must look into: `only-comment` and `only-document` (nothing that runs is cited), `reason` (nothing in the proof gives it), `sweeping` ("only" or "never" that the proof does not say), and `also-in` (files that have the name of the example of a recipe, and that the recipe does not cite).

Calls are parsed for Rust, Go, Java, Python, JavaScript, TypeScript (Node, Bun, and `tsconfig` paths), C, C++, C#, Kotlin, Scala, Swift, Ruby, PHP, shell, and Zig. Other languages can be cited and their arrows are name matches or inferred.

## Report

Lead with the path, reading time and a design decision that explains the example. State what the page leaves out, what remains uncertain and which checks ran. Check any disagreement between the documents and the code before calling it a bug. When the user requests an independent review, follow [verify.md](verify.md).
