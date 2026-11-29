# Figures

Each figure has a native file (`original.*`, never re-encoded), a raster `view`, frames when it moves, and text layers. Each layer keeps its provenance: `alt`, `label`, `title`, `caption`, `near` (a legend beside the drawing), `svg` (exact text from the drawing), and `ocr:<engine>`.

## Read in this order

1. Look at the images alone, before you open `source.md`. Write `blind.json`, for example `{"f01": "Three pairs of bars. The lower bar of each pair is shorter."}`, with an entry for each figure: what it is, what changes, and what a reader should see. Text beside an image changes what a model reports, so look first.
2. Then read `source.md`. Compare each image with `svg`, then OCR, then the caption and the alt text.
3. Read the sentences near it, and the link candidates.

For a figure with several panels, read one panel at a time.

## What you can state

| Reading | Meaning | Rule |
|---|---|---|
| `printed` | The number or label is drawn in the figure | Quote it from `svg` or `ocr` if you can. Look again if the engines disagree. |
| `structure` | Order, direction, shape, or connection | State it in words, with no new number. |
| `estimated` | A value read off an axis | State it as approximate, or leave it out. Models read these badly. |

Use `svg`, `ocr`, `caption`, or `alt` as the layer when the text is there. Use `"layer": "vision"` with a `reading` only when no layer has it.

## Moving figures

The view is the most complete frame that capture found. Check that it is the end state: a frame from the middle can show a false number. If the last state is not clear, look at all frames and say so.

## Role and use

- `role`: `evidence` (data), `interpretational` (explains a mechanism), `organizational` (structure or flow), `representational` (what a thing looks like), or `decorative`.
- `use`: `inline`, `fold` (listed, not shown), or `drop`.

Keep a figure inline when one of these is true:

- It holds a fact that a `must` or `should` unit needs and that no sentence has.
- The relation is spatial or has several parts, and words would take more time.
- It is the direct evidence for a main claim.

Keep few figures, with one for each idea. A mix of figure types for one idea has no reliable benefit. When you drop a decorative figure, drop its caption also.

One figure can have several roles. Judge the role against the claim that the figure supports and against what the reader knows.

Ask what the reader loses if the figure is gone. Compare figures in pairs; do not score them one by one. If two figures show the same data, keep one. Do not keep a figure because it looks similar to the text. Do not drop one because its caption repeats the text.

Write `links` to the units that it shows. Link candidates are hints from mentions, captions, shared numbers, and position. They are not proof.

## Conflicts

Compare one figure with the few sentences that make the same claim. Check labels, ranges, units, and totals. Add up printed counts. A conflict is a note for the reader, never a correction. Models miss about a third of conflicts even with the right pair in view, so do not write "no conflicts".
