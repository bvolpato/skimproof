# Onboarding a Brief to the Public Catalog

The skimproof website hosts a public catalog at `catalog.html` (backed by [demos/catalog.json](../demos/catalog.json), rendered briefs in `demos/pages/`, and light/dark previews in `demos/catalog/`).

## Quick start (3 steps)

1. **Capture** the upstream repository (or architecture docs):

   ```bash
   skimproof capture https://github.com/owner/project -o /tmp/project.skim \
     --for "a systems engineer or new contributor who needs to understand <project>'s architecture and core flows"
   ```

   For a specific subsystem inside a large repository, pass a subpath or `/tree/<branch>/<folder>` URL (for example, `torvalds/linux/tree/master/io_uring`).

2. **Generate and verify the brief**:

   - Follow `/tmp/project.skim/task.md` (`outline.json` -> `skimproof build` -> `focus.md` -> `notes.md` -> `brief.md` -> `skimproof build`).
   - Include genuine architecture/flow diagrams from `figures.txt` (skip logos and badges) and 1 to 2 custom grounded SVG diagrams (`![what to see](diagram.svg) [file:line-line ...]`) supporting `@media (prefers-color-scheme: dark)`.
   - Run an independent second reader on `/tmp/project.skim/check.task.md` and repair any refuted claims or critical omissions, then re-run `skimproof build /tmp/project.skim` until it exits `0` with `0` errors.

3. **Onboard and validate**:

   ```bash
   uv run scripts/catalog.py add /tmp/project.skim \
     --slug project \
     --title "Project" \
     --category "Systems & Kernels" \
     --tagline "One-sentence summary of what the project does." \
     --featured

   uv run scripts/catalog.py validate
   uv run python site/build.py
   ```

   `scripts/catalog.py add` copies `brief.html` to `demos/pages/<slug>.html`, renders light and dark preview screenshots (`demos/catalog/<slug>.webp` and `<slug>-dark.webp`) with Playwright, extracts live stats (commit, LOC, languages, reading time, figure/diagram counts, verification status), and updates `demos/catalog.json`.

## Publishing

Commit `demos/catalog.json`, `demos/pages/<slug>.html`, and `demos/catalog/<slug>*.webp` and push to `main`. The [Pages workflow](../.github/workflows/pages.yml) runs `site/build.py` and deploys `site/_out` automatically.
