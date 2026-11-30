"""A reading copy of the code: what the flows reach and what is central in each part. A long function keeps its calls, branches, and comments, with the real line numbers."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from pathlib import Path

from .bundle import tokens
from .codemap import Code, cite, open_code
from .codeplan import outline, part_of

WHOLE = 45  # lines of a function that stay as they are
DEPTH = 5

_KEEP = re.compile(
    r"^\s*(?://|#(?!\[)|/?\*|--|\"\"\"|''')|^\s*(?:\}?\s*else\b|if\b|elif\b|match\b|switch\b|case\b|for\b|while\b|loop\b|try\b|except\b|finally\b|\}?\s*catch\b|with\b|select\b|return\b|raise\b|throw\b|break\b|continue\b|async with\b|defer\b|go\b)"
    r"|\b(?:return|raise|throw|bail!|Err\(|panic!|yield|spawn\w*\(|Command::new|subprocess|fetch\(|INSERT|UPDATE|DELETE|SELECT|CREATE TABLE|environ|env::var|process\.env|rename\(|unlink|remove_file|write_all|write_text|commit\()|=>\s*\{?\s*$",
)


def skeleton(code: Code, y: dict, calls: set[int]) -> list[tuple[int, str]]:
    """The lines of a function to show. A row with the number 0 stands for lines that are left out."""
    a, b = y["start"], y["end"]
    lines = code.lines(y["path"])
    if b - a < WHOLE:
        return [(n, lines[n - 1]) for n in range(a, min(b, len(lines)) + 1)]
    keep = {a, a + 1, a + 2, b}
    n = a
    while n <= a + 14 and n <= b and not re.search(r"[{:]\s*$", lines[n - 1]):  # a signature over several lines
        keep.add(n)
        n += 1
    keep.add(n)
    last = ""
    for n in range(a, min(b, len(lines)) + 1):
        s = lines[n - 1]
        if n in calls or _KEEP.search(s):
            t = s.strip()
            if t != last:  # the same short line again and again says nothing new
                keep.add(n)
            last = t if len(t) < 16 else ""
    rows: list[tuple[int, str]] = []
    before = a - 1
    for n in sorted(k for k in keep if a <= k <= min(b, len(lines))):
        if n - before == 2 and before >= a:
            rows.append((before + 1, lines[before]))
        elif n - before > 2 and before >= a:
            rows.append((0, f"({n - before - 1} lines)"))
        rows.append((n, lines[n - 1]))
        before = n
    return rows


def write(d: Path, budget: int, flows: list[str] | None = None, parts: list[str] | None = None, name: str = "focus.md") -> int:
    """Write the reading copy for these flows and parts, or for all. Return its tokens."""
    code = open_code(d)
    o = outline(d)
    fs = [f for f in o["flows"] if flows is None or f["name"] in flows]
    ps = [x for x in o["parts"] if parts is None or x["name"] in parts]
    home = part_of(o, code)
    into: dict[int, int] = defaultdict(int)
    outof: dict[int, list[int]] = defaultdict(list)
    call_lines: dict[str, set[int]] = defaultdict(set)
    for caller, path, line, to, how in code.data["edges"]:
        call_lines[path].add(line)
        if how == "proved":
            into[to] += 1
            if caller >= 0 and to not in outof[caller]:
                outof[caller].append(to)
    live = {y["id"] for y in code.defs if not y["test"] and home.get(y["path"])}
    score: dict[int, float] = defaultdict(float)
    for f in fs:
        edge: list[int] = []
        seen: set[int] = set()
        for at in [f["start"], *(f.get("also") or [])]:
            p, _, line = str(at).partition(":")
            if code.find(p) and line.split("-")[0].isdigit():
                edge += [y["id"] for y in code.around(code.find(p), int(line.split("-")[0])) if y["kind"] != "class"][:1]
        through = set(f.get("through") or [])
        for k in range(DEPTH):
            nxt: list[int] = []
            for i in edge:
                y = code.defs[i]
                seen.add(i)
                # What is called from everywhere is a helper. What enters another part of the flow is a step.
                w = 10 / (k + 1) / (1 + 0.08 * into[i]) + (2.5 if home.get(y["path"]) in through else 0) + min(3.0, 0.25 * len(outof[i]))
                score[i] = max(score[i], w)
                nxt += [t for t in outof[i] if t in live and t not in seen]
            edge = sorted(dict.fromkeys(nxt), key=lambda t: -(len(outof[t]) + (4 if home.get(code.defs[t]["path"]) in through else 0)))[:30]
    per: dict[str, list[int]] = defaultdict(list)
    for i in live:
        y = code.defs[i]
        if y["kind"] in ("function", "method", "class"):
            per[home[y["path"]]].append(i)
    rank = {p: n for n, p in enumerate(code.data["core"])}
    for x in ps:
        best = sorted(per.get(x["name"], []), key=lambda i: -(math.sqrt(into[i]) + 1.2 * math.sqrt(len(outof[i])) + (2 - rank[code.defs[i]["path"]] / 20 if code.defs[i]["path"] in rank else 0) + (1 if code.defs[i]["kind"] == "class" and into[i] + len(outof[i]) else 0)))
        for n, i in enumerate(best[:16]):
            score[i] = max(score[i], 6.5 - 0.35 * n)
    wanted = {x["name"] for x in ps}
    used, chosen = 0, []
    for i in sorted(score, key=lambda i: -score[i]):
        y = code.defs[i]
        if parts is not None and home.get(y["path"]) not in wanted and score[i] < 3:
            continue
        rows = skeleton(code, y, call_lines[y["path"]]) if y["kind"] != "class" else [(n, t) for n, t in enumerate(code.lines(y["path"])[y["start"] - 1 : min(y["end"], y["start"] + 24)], y["start"])]
        cost = tokens("".join(f"{n}\t{x}\n" for n, x in rows), code=True) + 20
        if used + cost > budget:
            continue
        used += cost
        chosen.append((y, rows))
    chosen.sort(key=lambda c: (home.get(c[0]["path"], ""), c[0]["path"], c[0]["start"], -c[0]["end"]))
    out = [f"# Code to read in {code.data['name']}", "", "Functions that the flows reach, and the central ones of each part. The numbers are the lines of the file. \"(12 lines)\" means that 12 lines are left out here: open the file if they matter.", ""]
    part, shown = None, None
    end = 0
    for y, rows in chosen:
        last = max((n for n, _ in rows), default=0)
        if y["path"] == shown and last <= end:
            continue  # inside a type that is already here
        if home.get(y["path"]) != part:
            part = home.get(y["path"])
            out += ["", f"# {part}", ""]
        body = []
        for n, t in rows:
            if n and y["path"] == shown and n <= end:
                continue
            body.append(f"{n}\t{t}" if n else f"\t{t}")
        left = y["end"] - last
        out += [f"## {cite(y['path'])}:{y['start']}-{y['end']} {y['owner'] + '.' if y['owner'] else ''}{y['name']}", *body, *([f"\t({left} lines)"] if left > 0 else []), ""]
        shown, end = y["path"], max(end, last) if y["path"] == shown else last
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(out)) + "\n"
    (d / name).write_text(text, encoding="utf-8")
    return tokens(text, code=True)
