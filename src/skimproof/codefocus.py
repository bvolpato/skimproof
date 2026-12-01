"""A reading copy of the code: what the flows reach and what is central in each part. A long function keeps its calls, branches, and comments, with the real line numbers."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from itertools import zip_longest
from pathlib import Path

from .bundle import tokens
from .codemap import Code, cite, open_code
from .codeplan import outline, part_of

WHOLE = 60  # lines of a function that stay as they are
CAP = 1_900  # tokens of one longer function. What is left out has its line numbers, so that it can be opened.
DEPTH = 4  # calls from a step of a flow
FLOWS = 0.85  # of the reading copy is for the flows, and the rest for what is central in each part

_CONTROL = re.compile(r"^\s*(?:\}?\s*else\b|if\b|elif\b|match\b|switch\b|case\b|for\b|while\b|loop\b|try\b|except\b|finally\b|\}?\s*catch\b|with\b|select\b|return\b|break\b|continue\b|async with\b|defer\b|go\b)|=>\s*\{?\s*$")
_STATE = re.compile(r"\b(?:INSERT|UPDATE|DELETE|CREATE TABLE|REPLACE INTO|ON CONFLICT)\b|\b(?:rename|unlink|remove_file|write_all|write_text|write_bytes|WriteFile|json\.dump|persist|flush|fsync|lock|flock|acquire|commit)\w*\(|\b(?:spawn\w*\(|Command::new|subprocess|exec\.Command|Popen|go func|Thread\()|\benviron|env::var|process\.env|Getenv")
_FAIL = re.compile(r"\b(?:raise|throw|bail!|Err\(|panic!|return err|Errorf|except|catch|else|default:|[Tt]imeout|[Rr]etr(?:y|ies)|[Ff]allback)\b")
_NOTE = re.compile(r"^\s*(?://|#(?!\[|include|define)|/?\*|--|\"\"\"|\'\'\')")


def skeleton(code: Code, y: dict, calls: set[int], steps: set[int] = frozenset()) -> list[tuple[int, str]]:
    """The lines of a function to show: its head, its calls, where it fails, and what it stores. `steps` are calls that go on with a flow. A row with the number 0 stands for lines that are left out."""
    lines = code.lines(y["path"])
    a, b = y["start"], min(y["end"], len(lines))
    if b - a < WHOLE:
        return [(n, lines[n - 1]) for n in range(a, b + 1)]
    worth: dict[int, float] = {}

    def add(n: int, v: float) -> None:
        if a <= n <= b:
            worth[n] = max(worth.get(n, 0), v)

    n = a
    while n <= a + 14 and n <= b and not re.search(r"[{:]\s*$", lines[n - 1]):  # a signature over several lines
        add(n, 9)
        n += 1
    for k in (a, a + 1, a + 2, n):
        add(k, 9)
    add(b, 3)
    for n in range(a, b + 1):
        s = lines[n - 1]
        if n in steps:
            add(n, 6)
            for k in (-2, -1, 1, 2):  # the condition of a call, and what comes of it
                add(n + k, 2.5)
        elif n in calls:
            add(n, 2.2)
        if _STATE.search(s):
            add(n, 4.5)
            add(n - 1, 2.4)
            add(n + 1, 2.4)
        if _FAIL.search(s):
            add(n, 2.6)
            add(n + 1, 1.5)
        if _CONTROL.search(s):
            add(n, 1.6)
        if _NOTE.match(s):
            add(n, 2.0 if n < a + 25 else 1.3)
    keep, cost = set(), 0
    for n in sorted(worth, key=lambda n: (-worth[n], n)):
        c = tokens(f"{n}\t{lines[n - 1]}\n", code=True)
        if cost + c <= CAP:
            cost += c
            keep.add(n)
    rows: list[tuple[int, str]] = []
    before = a - 1
    for n in sorted(keep):
        if n - before == 2 and before >= a:
            rows.append((before + 1, lines[before]))
        elif n - before > 2 and before >= a:
            rows.append((0, f"({n - before - 1} lines)"))
        rows.append((n, lines[n - 1]))
        before = n
    return rows


def _at(code: Code, at: object) -> int | None:
    """The function at a place such as src/cli.rs:120."""
    p, _, line = str(at).partition(":")
    q, n = code.find(p), line.split("-")[0]
    return next((y["id"] for y in code.around(q, int(n)) if y["kind"] != "class"), None) if q and n.isdigit() else None


def _choose(d: Path, code: Code, o: dict, budget: int, flows: list[str] | None = None, parts: list[str] | None = None) -> list[tuple[dict, list[tuple[int, str]]]]:
    """The functions to read, and the lines of each: the steps of each flow and what they call, and then the central ones of each part, each in turn."""
    fs = [f for f in o["flows"] if flows is None or f["name"] in flows]
    ps = [x for x in o["parts"] if parts is None or x["name"] in parts]
    home = part_of(o, code)
    into: dict[int, float] = defaultdict(float)
    outof: dict[int, dict[int, float]] = defaultdict(dict)
    at: dict[int, dict[int, list[int]]] = defaultdict(lambda: defaultdict(list))
    call_lines: dict[str, set[int]] = defaultdict(set)
    for caller, path, line, to, how in code.data["edges"]:
        call_lines[path].add(line)
        into[to] += 1 if how == "proved" else 0.3
        if caller >= 0 and caller != to:
            outof[caller][to] = max(outof[caller].get(to, 0), 1 if how == "proved" else 0.5)
            at[caller][to].append(line)
    live = {y["id"] for y in code.defs if not y["test"] and home.get(y["path"])}
    score: dict[int, float] = defaultdict(float)
    of: dict[str, dict[int, float]] = {}
    for f in fs:
        through = set(f.get("through") or [])
        seen: dict[int, float] = {}
        edge = {i: 10.0 for i in (_at(code, x) for x in [f["start"], *(f.get("steps") or []), *(f.get("also") or [])]) if i is not None}
        for _ in range(DEPTH):
            after: dict[int, float] = {}
            for i, s in edge.items():
                if seen.get(i, 0) >= s:
                    continue
                seen[i] = s
                for to, sure in outof[i].items():
                    if to in live:
                        # What is called from everywhere is a helper. What enters another part of the flow is a step.
                        enters = home.get(code.defs[to]["path"]) in through and home.get(code.defs[to]["path"]) != home.get(code.defs[i]["path"])
                        v = 0.55 * s * sure / (1 + 0.08 * into[to]) ** 0.5 + (2.5 * sure if enters else 0) + min(1.5, 0.08 * len(outof[to]))
                        after[to] = max(after.get(to, 0), min(v, 0.95 * s))
            edge = dict(sorted(after.items(), key=lambda kv: -kv[1])[:30])
        of[f["name"]] = seen
        for i, s in seen.items():
            score[i] = max(score[i], s)
    per: dict[str, list[int]] = defaultdict(list)
    for i in live:
        if code.defs[i]["kind"] in ("function", "method", "class"):
            per[home[code.defs[i]["path"]]].append(i)
    rank = {p: n for n, p in enumerate(code.data["core"])}

    def central(i: int) -> float:
        y = code.defs[i]
        return math.sqrt(into[i]) + 1.2 * math.sqrt(len(outof[i])) + (2 - rank[y["path"]] / 20 if y["path"] in rank else 0) + (1 if y["kind"] == "class" and into[i] + len(outof[i]) else 0)

    best = [sorted(per.get(x["name"], []), key=lambda i: -central(i))[:40] for x in ps]
    matter = set(sorted(score, key=lambda i: -score[i])[:400]) | {i for b in best for i in b[:16]}
    wanted = {x["name"] for x in ps}
    chosen: dict[int, list[tuple[int, str]]] = {}
    used = 0

    def take(lists: list[list[int]], limit: float) -> None:
        nonlocal used
        for i in dict.fromkeys(i for row in zip_longest(*lists) for i in row if i is not None):
            y = code.defs[i]
            if i in chosen or (parts is not None and home.get(y["path"]) not in wanted and score[i] < 3):
                continue
            steps = {n for to, ns in at[i].items() if to in matter and (score[to] > 1.2 or home.get(code.defs[to]["path"]) != home.get(y["path"])) for n in ns}
            rows = skeleton(code, y, call_lines[y["path"]], steps) if y["kind"] != "class" else [(n, x) for n, x in enumerate(code.lines(y["path"])[y["start"] - 1 : min(y["end"], y["start"] + 24)], y["start"])]
            cost = tokens("".join(f"{n}\t{x}\n" for n, x in rows), code=True) + 20
            if used + cost <= limit:
                used += cost
                chosen[i] = rows

    take([sorted(x, key=lambda i: -x[i]) for x in of.values()], budget * FLOWS)
    take(best, budget)
    take([sorted(score, key=lambda i: -score[i])], budget)
    return [(code.defs[i], rows) for i, rows in chosen.items()]


def write(d: Path, budget: int, flows: list[str] | None = None, parts: list[str] | None = None, name: str = "focus.md") -> int:
    """Write the reading copy for these flows and parts, or for all. Return its tokens."""
    code = open_code(d)
    o = outline(d)
    home = part_of(o, code)
    chosen = _choose(d, code, o, budget, flows, parts)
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
