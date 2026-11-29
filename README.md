<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/wordmark-dark.svg">
    <img src="assets/wordmark.svg" width="340" alt="skimproof">
  </picture>
</p>

<p align="center"><strong>Skim the text. Keep the proof.</strong></p>

<p align="center">
  <a href="https://bvolpato.github.io/skimproof/"><b>Site and live example</b></a> ·
  <a href="evals/RESULTS.md">Results</a> ·
  <a href="docs/RESEARCH.md">Research</a>
</p>

`skimproof` turns a long technical document into a short brief in which every sentence is anchored to the source, the figures that matter are kept, and every omission is listed. It is a command-line tool and a skill for coding agents: the agent reads, and the tool does the deterministic work.

<p align="center">
  <a href="https://bvolpato.github.io/skimproof/#example"><img src="assets/example.png" width="820" alt="A source on the left and its brief on the right. Two threads join a limit in the brief to the source sentences that it rests on, with the verdict of an independent reader below."></a>
</p>

## Why

A summary that reads well can still drop a limit, attach a number to the wrong noun, or turn "in our tests" into a general rule. A reader cannot see that. skimproof makes the checks explicit:

- Each brief sentence cites units, and each unit quotes the source word for word.
- Each source sentence is either in a unit or written off with a reason, so nothing goes missing silently.
- Each figure is read before its caption, and facts that only the figure holds are listed. A frame from the middle of an animation is not a result.
- An independent agent judges each sentence against its quotes and the sentences around them.

## Evidence

Two tests on fresh public documents, planned and published before any brief existed ([evals/CONFIRM.md](evals/CONFIRM.md), [evals/confirm](evals/confirm)):

- **Coverage is kept.** Fresh readers answered 75.6% of 90 questions from a skimproof brief, from a one-shot brief, and from a brief that its writer reviewed. No text scored 0, and the full document scored 100.
- **Few errors.** 0 errors in about 110 sentences, against 2 for one-shot and 1 for self-review. The auditors found 96% of errors that were planted on purpose. The difference is too small to be meaningful, because all three were already clean.
- **Planted errors are fixed.** 24 of 24. A fresh reviewer without the tool also fixed 24 of 24.

So a skimproof brief is as complete and as accurate as a careful fresh review, at about four times the cost. It is not a better editor. What it adds is a record that a person can check: the quotes behind each sentence, a verdict for each sentence, and everything that was left out. One model family, three documents, and model readers instead of people. Earlier designs, and why they changed, are in [evals/RESULTS.md](evals/RESULTS.md). The [research page](docs/RESEARCH.md) gives the source of each rule and what it does not show.

## Install

```bash
uvx --from "skimproof[ocr] @ git+https://github.com/bvolpato/skimproof@v0.4.0" skimproof --help
uvx playwright install chromium-headless-shell   # one time
```

Add the skill to your agent:

```bash
# Claude Code plugin marketplace
claude plugin marketplace add bvolpato/skimproof && claude plugin install skimproof@skimproof

# Other agents: copy the skill folder
git clone https://github.com/bvolpato/skimproof && cp -R skimproof/skills/skimproof ~/.agents/skills/
```

Then ask your agent: "Brief me on this article" with a link, an HTML or Markdown file, or a PDF. Give several links, or a folder, to get one brief of all of them, with categories and a contents list.

## How it works

1. **Capture.** A headless browser renders the page. Duplicated text and sticky headers go away, code loses its line numbers, and moving drawings are captured at their end state. Figures stay in their native format, with alt text, caption, SVG text, and OCR as separate layers.
2. **Figures.** The agent looks at each image before it reads any text about it.
3. **Draft.** One dense brief, within a word budget.
4. **Prove.** A ledger gives each sentence its quotes. Checks compare numbers, bounds, and scope.
5. **Account.** `skimproof todo` lists the source sentences that nothing covers, with limits first.
6. **Verify.** A fresh agent judges each sentence. The tool asks for a new verdict for each edited sentence.
7. **Render.** One page with the brief, the source quotes, what was cut, conflicts, and recall questions for later.

## Commands

| Command | Use |
|---|---|
| `skimproof ingest <url, file, or folder> ... -o B` | Capture one or more documents into a bundle. `-` reads Markdown from standard input |
| `skimproof outline B` | Documents and headings with sentence ranges and word counts |
| `skimproof figures B` | List figure images, with no text |
| `skimproof check B --stage ledger\|brief\|final` | Run the checks |
| `skimproof todo B` | Uncovered source sentences, riskiest first |
| `skimproof pairs B [--split N] [--new]` | Worksheet for one or more independent checkers |
| `skimproof render B` | Write `brief.html` |
| `skimproof stats B` | Counts |

## Wikis and fetch tools

Text from a wiki, a fetch tool, or an MCP server goes in a folder, with a title, a link, a group, and a date in front matter. [sources.md](skills/skimproof/references/sources.md) has the format and the checks for lost images. For Confluence, `skills/skimproof/scripts/confluence-pages` saves pages, the pages below them, and their images.

## Development

```bash
uv sync --locked --group dev --config-file uv.toml
uv run --config-file uv.toml pytest -q
```

Lock with `uv lock --config-file uv.toml`. A plain `uv lock` can copy settings from your own uv config into the lockfile.

## Privacy

The tool stores nothing outside the bundle directory. Capture uses a browser on your machine and downloads only the page and its images. Local file names are kept, but local paths are not. Your agent decides where the text goes, so use it with documents that your model provider may see.

## Limits

- Text and images only. A table drawn as an image is read by OCR, not as rows. Audio and video files are not read.
- Capture runs page scripts, so do not point it at a page that you would not open.
- The checks prove form. A verdict from a model is evidence, not proof.
- Long sources cost a lot. The proof costs about 5 times a one-shot brief.

MIT license. The bundled `copy-as-markdown` library is MIT, see `src/skimproof/vendor`.
