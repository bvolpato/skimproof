# Ledger

`ledger.json` is the only list of what the brief can say.

```json
{
 "title": "Short title",
 "reader": "What the reader knows, and what the reading is for",
 "units": [
  {"id": "u01", "tier": "must", "type": "claim",
   "text": "Standalone restatement. Names the subject, the population, and the condition.",
   "anchors": [{"s": "s0012", "quote": "The whole source sentence, copied exactly."}],
   "supports": [], "limits": [], "depends": [], "contradicts": [], "shows": ["f03"]},
  {"id": "u02", "tier": "should", "type": "derived", "text": "Delay fell by 81%.",
   "derived": {"expr": "(48-9)/48", "value": "81%"}, "depends": ["u01"],
   "anchors": [{"s": "s0012", "quote": "..."}]},
  {"id": "u03", "tier": "should", "type": "evidence", "text": "The outer zone was slowest, at 96 minutes.",
   "anchors": [{"fig": "f03", "layer": "ocr:rapidocr", "quote": "96"}], "supports": ["u01"], "shows": ["f03"]}
 ],
 "writeoffs": [{"ids": ["s0030-s0034"], "reason": "boilerplate"}, {"ids": ["s0009"], "reason": "restates:u01"}],
 "figures": [{"id": "f03", "role": "evidence", "use": "inline", "reason": "Only source of zone values", "links": ["u03"]}],
 "conflicts": [{"note": "The text says up to 100 replicas (s0230). The chart stops at 75 (f11)."}]
}
```

If the user sets a hard word limit, put it in `budget_words` in the main ledger. Otherwise omit the field. The optional length target in `plan.json` is a guide for the writer.

## Units

- `type` is `claim`, `evidence`, `mechanism`, `definition`, `caveat`, `action`, `example`, `context`, `conflict`, or `derived`. The page labels a `caveat` "Keep in mind" and a `conflict` "Source contradicts itself", or "Documents disagree" when its anchors are in different documents.
- `tier` is `must`, `should`, or `could`. A `must` unit has to be in the brief. Ask: if this unit is absent, would the reader decide or act wrongly? Main points come before quotable details.
- Quote the whole sentence. Short clips hide limits, and checkers judge whole sentences better.
- Keep a qualifier in the same unit as the claim that it changes. Do not split "fast in synthetic tests" into two units.
- Add only the words that a standalone reading needs. Each added name or condition must be in the quote or in the sentences next to it.
- Use two or more anchors when a claim needs two sentences.

## Edges

- `supports`: this evidence supports that unit.
- `limits`: this caveat limits that unit. A caveat must have a target.
- `depends`: that unit must be read first.
- `contradicts`: the source disagrees with itself. Add a `conflicts` note too. If the reader needs it in the brief, use a `conflict` unit with the two places as anchors, and give the note `"unit": "u45"` so that the page does not show it two times. A conflict is not a limit. Notes and figure reasons are shown to the reader: put sentence IDs in parentheses, for example `(s0230)`, which become links, and do not name units.
- `shows`: this figure shows the unit.

## Write-offs

`reason` starts with `boilerplate`, `navigation`, `caption`, `duplicate`, `restates:uNN`, `transition`, `known`, `detail`, or `example`. If a written-off sentence has a limit or a negation, the check warns. Keep the sentence, or add `"checked": true` after you read it again. Do not put `checked` on a range before you see its warnings, because it hides them.

A `duplicate` reason can name a sentence, for example `duplicate:s0012`.

Do not change a tier or a type, or cut an anchor, only to clear a warning. Change it only if the unit was wrong.

A sentence is in a unit or in a write-off, never in both. A write-off with `"rest": true` covers only what is left in its range, for example `{"ids": ["s0100-s0240"], "reason": "detail: template catalog", "rest": true}`. Write it last.

Look hard at the last third of the source. Authors put their limits there.
