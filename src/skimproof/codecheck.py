"""Checks of a page about code: each citation is a place that exists, each name is real, and each arrow is a call that the syntax shows."""

from __future__ import annotations

import ast
import re
from pathlib import Path, PurePosixPath

from .codemap import Code
from .codeplan import check_outline, outline, part_of, size, source_lines

WIDE, TOO_WIDE = 60, 140  # lines in one citation
CITE = re.compile(r"([^\s\[\],]+):(\d{1,9})(?:-(\d{1,9}))?$")
LABEL = {"proved": "proved", "name": "name match", "inferred": "inferred"}


def anchor(code: Code, cite: str) -> dict | None:
    """The lines that a citation names, or None if they do not exist."""
    m = CITE.fullmatch(cite)
    path = code.find(m[1]) if m else ""
    if not m or not path:
        return None
    a, b = int(m[2]), int(m[3] or m[2])
    n = len(code.lines(path))
    if not 1 <= a <= b <= n:
        return None
    return {"code": path, "a": a, "b": b, "quote": code.text(path, a, b)}


def values(code: Code, anchors: list[dict]) -> list[dict]:
    """The lines that give the values of the constants in these lines: OUTBOX = "outbox.json". They go with the proof, so that its reader sees the value."""
    out: list[dict] = []
    have = {(a["code"], n) for a in anchors if a.get("code") for n in range(a["a"], a["b"] + 1)}
    for a in anchors:
        for name in dict.fromkeys(re.findall(r"(?<![\w.])_?[A-Z][A-Z0-9_]{3,}\b", a["quote"])) if a.get("code") else ():
            found = [y for y in code.by_name.get(name, []) if y["kind"] == "const" and not y["test"]]
            found = [y for y in found if y["path"] == a["code"]] or found
            if len(found) == 1 and (found[0]["path"], found[0]["start"]) not in have and len(out) < 3:
                y = found[0]
                line = code.text(y["path"], y["start"], y["start"])
                if len(line) < 180 and re.search(r"[=:]\s*\S", line):
                    out.append({"code": y["path"], "a": y["start"], "b": y["start"], "quote": line, "value": name})
                    have.add((y["path"], y["start"]))
    return out


def wiring(code: Code, s: dict) -> list[dict]:
    """For a step that no call shows: the lines where the name that is called gets the function or the type that runs, such as self.reader = FileReader(path)."""
    memo_w = code.__dict__.setdefault("_wiring", {})
    key = (s.get("call"), s.get("to"), s.get("t"))
    if key not in memo_w:
        memo_w[key] = _wiring(code, s)
    return memo_w[key]


def _wiring(code: Code, s: dict) -> list[dict]:
    call, to = anchor(code, s.get("call") or ""), anchor(code, s.get("to") or "")
    if not call or not to:
        return []
    used = set(re.findall(r"([A-Za-z_]\w{3,})\s*(?:\(|\?\.\()", call["quote"])) | set(re.findall(r"\.([A-Za-z_]\w{3,})", call["quote"]))
    goals = {_last(s["t"]), *(i for i in _ids(s["t"]) if len(i) > 3)}
    out: list[dict] = []
    memo = code.__dict__.setdefault("_texts", {})
    some = {p for g in goals for p in code.holding(g)} if code.large else code.files
    for p in sorted(some, key=lambda p: (p not in (call["code"], to["code"]), p)):
        if code.files.get(p, {}).get("k") != "source" or not used or len(out) >= 2:
            continue
        if p not in memo:
            memo[p] = code.read(p) if p in code.paths else ""
        if not any(g in memo[p] for g in goals) or not any(u in memo[p] for u in used):
            continue
        for n, line in enumerate(code.lines(p), 1):
            if len(line) < 200 and any(g in line for g in goals):
                m = re.search(r"([A-Za-z_]\w{3,})\s*(?::=|=(?![=>])|:(?!:))\s*(.*)$", line)
                if m and m[1] in used and any(re.search(rf"\b{re.escape(g)}\b", m[2]) for g in goals) and not (p == call["code"] and call["a"] <= n <= call["b"]):
                    out.append({"code": p, "a": n, "b": n, "quote": line, "value": m[1]})
                    break
    return out


def _places(code: Code, text: str) -> tuple[list[tuple[str, int, int]], set[int]]:
    """The lines of code and the sentences of documents that a text cites."""
    lines: list[tuple[str, int, int]] = []
    said: set[int] = set()
    for group in re.findall(r"\[([^\[\]]+)\]", text):
        for word in re.split(r"[\s,;]+|->|~>", group):
            if m := CITE.fullmatch(word):
                if path := code.find(m[1]):
                    lines.append((path, int(m[2]), int(m[3] or m[2])))
            elif m := re.fullmatch(r"s?(\d{1,9})(?:-s?(\d{1,9}))?", word):
                said |= set(range(int(m[1]), min(int(m[2] or m[1]), int(m[1]) + 60) + 1))
    return lines, said


def notes(d: Path, code: Code) -> tuple[list[tuple[str, list[str]]], list[str]]:
    """The questions of notes.md with their facts, and what is not complete."""
    from .bundle import load
    from .checks import _cited

    p = d / "notes.md"
    if not p.exists():
        return [], [f"{p} is not there. It has the questions and the facts that the page must answer."]
    asked: list[tuple[str, list[str]]] = []
    for line in p.read_text(encoding="utf-8", errors="replace").split("\n"):
        if m := re.match(r"\s*(?:[#*-]+\s*)?Q(?:uestion)?\s*\d*\s*[:.)]\s*(\S.*)", line):
            asked.append((m[1].strip("* "), []))
        elif asked and (m := re.match(r"\s*[-*]\s+(\S.*)", line)):
            asked[-1][1].append(m[1])
    bad = []
    need = sum(size(source_lines(code))[3])
    distinct = {" ".join(q.split()).casefold() for q, _ in asked}
    if len(distinct) < need:
        bad.append(f"Found {len(distinct)} distinct questions. Write {need}, each on a line that starts with `Q:`. Put the facts below it, each on a line that starts with `- `.")
    ids = {int(s["id"][1:]) for s in load(d)["sentences"]}
    for q, facts in asked:
        shown = set()
        for f in facts:
            body, cites = _cited(f, True)
            if not body or not cites:
                bad.append(f"Missing a fact or its citation in {f[:100]!r}.")
                continue
            valid = True
            for c in cites:
                if m := re.fullmatch(r"s?(\d{1,9})(?:-s?(\d{1,9}))?", c):
                    a, b = int(m[1]), int(m[2] or m[1])
                    if a <= b and b - a < len(ids) and all(i in ids for i in range(a, b + 1)):
                        continue
                elif anchor(code, c):
                    continue
                bad.append(f"{q[:90]!r} cites an invalid place [{c}].")
                valid = False
            if valid:
                shown.add(body)
        if len(shown) < 3:
            bad.append(f"{q[:90]!r} has {len(shown)} fact{'s' * (len(shown) != 1)} with a place that exists. Write 3 to 5, each with its lines or sentences in brackets.")
    return asked, bad


def unsaid(d: Path, code: Code) -> list[str]:
    """The facts of notes.md whose place the page does not cite."""
    asked, _ = notes(d, code)
    lines, said = _places(code, (d / "brief.md").read_text(encoding="utf-8", errors="replace"))
    by: dict[str, list[tuple[int, int]]] = {}
    for p, a, b in lines:
        by.setdefault(p, []).append((a, b))
    out = []
    for q, facts in asked:
        for f in facts:
            mine, docs = _places(code, f)
            if (mine or docs) and not docs & said and not any(a <= y and x <= b for p, x, y in mine for a, b in by.get(p, [])):
                out.append(f"{re.sub(r'\s*\[[^\]]*\]', '', f)[:110]} ({q[:50]})")
    return out


def why_lost(code: Code, cite: str) -> str:
    m = CITE.fullmatch(cite)
    if not m:
        return cite
    path = code.find(m[1])
    if path:
        return f"{cite} ({path} has {len(code.lines(path)):,} lines)"
    name = m[1].rsplit("/", 1)[-1]
    near = sorted(p for p in code.paths if p.rsplit("/", 1)[-1] == name)
    return f"{cite} (" + (f"do you mean {' or '.join(near[:3])}?" if near else "no such file in code/") + ")"


def numbers(text: str) -> set[str]:
    """The values that lines of code state, also as 64 * 1024, 1 << 20, 0xFF, 30_000, 0.85 as 85, or a time in other units."""
    out: set[float] = set()
    number = r"(?:0x_?[0-9a-fA-F][0-9a-fA-F_]{0,17}|\d[\d_]{0,18}(?:\.\d{1,12})?)"
    for line in text.split("\n"):
        for m in re.finditer(rf"(?<![\w.]){number}(?![\da-fA-F])(?:\s*(?:\*|<<|\+|-)\s*{number})*", line):
            raw = m[0]
            vals = [float(int(x.replace("_", ""), 16)) if x.startswith("0x") else float(x.replace("_", "")) for x in re.findall(number, raw)]
            out.update(vals)
            if len(vals) > 1:
                try:
                    out.add(_value(ast.parse(raw.replace("_", ""), mode="eval").body))
                except (SyntaxError, ValueError, OverflowError):
                    pass
    for v in list(out):
        out |= {v / k for k in (60, 3600, 1000, 1024, 1024**2, 1024**3, 86400, 1_000_000) if v and v % k == 0}
        out |= {x for x in (v / 1000, v / 60) if v >= 1 and round(x, 2) == x}
        if 0 < v < 1:
            out.add(round(v * 100, 6))
    return {f"{v:g}" if v < 1e6 else str(int(v)) if v == int(v) else f"{v:g}" for v in out if v < 1e18}


_SECONDS = {"ms": 0.001, "s": 1, "min": 60, "h": 3600, "d": 86400}
_SAID = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)[ -]?(ms|milliseconds?|s|secs?|seconds?|min|mins|minutes?|h|hrs?|hours?|days?)\b")
_HINT = (("ms", r"milli|_ms\b|(?<=\d)ms\b|\bms\b|Millis"), ("min", r"minute|_mins?\b|\bmins\b"), ("h", r"hour|_hrs?\b"), ("d", r"\bdays?\b|_days?\b|_DAYS?\b"), ("s", r"second|_secs?\b|\bsecs\b|from_secs|_SECS?\b|(?<=\d)s\b"))


def times(said: str, lines: str) -> list[str]:
    """A time in a statement whose unit is not the unit of that number in the cited lines."""
    out = []
    for m in _SAID.finditer(said):
        n = float(m[1].replace(",", ""))
        k = next(x for x in _SECONDS if m[2].startswith({"ms": ("ms", "milli"), "s": ("s",), "min": ("min",), "h": ("h",), "d": ("d",)}[x]))
        seen: list[str] = []
        for line in lines.split("\n"):
            vals = {float(x.replace("_", "")) for x in re.findall(r"(?<![\w.])\d[\d_]{0,15}(?:\.\d{1,9})?", line)}
            hint = next((h for h, p in _HINT if re.search(p, line, re.IGNORECASE)), "")
            if not hint:
                if n in vals:
                    seen = []
                    break  # the line does not say the unit
                continue
            if any(abs(v * _SECONDS[hint] - n * _SECONDS[k]) < 1e-9 * max(1.0, n * _SECONDS[k]) for v in vals):
                seen = []
                break
            if n in vals:
                seen.append(hint)
        if seen:
            out.append(f"{m[0]}: in the cited lines, {m[1]} is in {'/'.join(sorted(set(seen)))}")
    return out


def _value(n: ast.expr) -> float:
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
        return float(n.value)
    if isinstance(n, ast.BinOp):
        a, b = _value(n.left), _value(n.right)
        if isinstance(n.op, ast.Mult):
            return a * b
        if isinstance(n.op, ast.Add):
            return a + b
        if isinstance(n.op, ast.Sub):
            return a - b
        if isinstance(n.op, ast.LShift) and 0 <= b < 63:
            return float(int(a) << int(b))
    raise ValueError("not a number")


def _last(symbol: str) -> str:
    """The name that a call line must hold: Store::open() is open, and Foo.__init__ is Foo."""
    ids = re.findall(r"[A-Za-z_$][\w$]*", re.sub(r"[(<].*$", "", symbol))
    if not ids:
        return symbol
    return ids[-2] if len(ids) > 1 and ids[-1] in ("__init__", "constructor", "__call__") else ids[-1]


def _ids(symbol: str) -> list[str]:
    return re.findall(r"[A-Za-z_$][\w$]*", re.sub(r"[(<].*$", "", symbol))


def _fits(y: dict, symbol: str) -> bool:
    """Is this the definition that the symbol names? Cache.save_run is not Store.save_run, and runner.run can be run in runner.py."""
    ids = _ids(symbol)
    name = _last(symbol)
    if not ids or name not in (y["name"], y["owner"]) or (y["name"] != name and y["name"] not in ("__init__", "constructor", "new")):
        return False
    before = ids[: ids.index(name)]
    if not before:
        return True
    where = [*re.split(r"[/.]", y["path"]), y["owner"], y["name"]]
    return before[-1] in where or before[-1] in ("self", "this", "crate", "Self", "super") or before[-1].replace("-", "_") in where


def step(code: Code, b: dict) -> tuple[str, list[str]]:
    """What proves an arrow, and what is wrong with it."""
    s = b["step"]
    call, to = s.get("call"), s.get("to")
    if not call or not to:
        return "", ["an arrow cites the line of the call and the target: [src/a.rs:10 -> src/b.rs:20]"]
    ca, ta = anchor(code, call), anchor(code, to)
    if not ca or not ta:
        return "", []  # the citation is already an error
    dst_name = _last(s["t"])
    bad: list[str] = []
    parsed = bool(code.by_path.get(ca["code"]))
    sources = [y for y in code.by_path.get(ca["code"], []) if _fits(y, s["s"]) and y["start"] <= ca["b"] and ca["a"] <= y["end"]]
    body = parsed and re.search(r"\b(?:main|file|module|script)\b", s["s"], re.IGNORECASE) and not code.around(ca["code"], ca["a"])
    if parsed and not sources and not body:
        around = code.around(ca["code"], ca["a"])
        bad.append(f"{call} is not inside `{s['s']}`" + (f", but inside `{around[0]['owner'] + '.' if around[0]['owner'] else ''}{around[0]['name']}`" if around else ", but in the body of the file"))
    inside = [n for n in range(ca["a"], ca["b"] + 1) if not parsed or body or any(y["start"] <= n <= y["end"] for y in sources)]
    goal = [y for y in code.by_path.get(ta["code"], []) if _fits(y, s["t"]) and y["start"] <= ta["b"] and ta["a"] <= y["end"]]
    if not goal and (code.by_path.get(ta["code"]) or not re.search(rf"\b{re.escape(dst_name)}\b", ta["quote"])):
        other = [y for y in code.by_name.get(dst_name, []) if not y["test"] and _fits(y, s["t"])]
        if not (any(y["kind"] in ("const", "macro") for y in code.by_name.get(dst_name, [])) and re.search(rf"\b{re.escape(dst_name)}\b", ta["quote"])):
            bad.append(f"{to} is not `{s['t']}`" + (f". It is at {other[0]['path']}:{other[0]['start']}" if len(other) == 1 else ""))
    ids = {y["id"] for y in goal}
    mine = {y["id"] for y in sources}
    # A nested callback can run long after its enclosing function returns.
    at = [e for n in inside for e in code.calls_at.get((ca["code"], n), []) if e[0] in mine or (body and e[0] < 0)]
    if not bad and any(e[3] in ids and e[4] == "proved" for e in at):  # also under another name: from runner import run as run_work
        return "proved", bad
    if s["arrow"] in ("~>", "⇢"):
        return "inferred", bad
    if not any(re.search(rf"(?<![\w$]){re.escape(dst_name)}(?![\w$])", code.text(ca["code"], n, n)) for n in inside or range(ca["a"], ca["b"] + 1)):
        bad.append(f"{call} does not name `{dst_name}`. Cite the line of the call, or use ~> if no line calls it by name")
        return "", bad
    hits = [e for e in at if code.defs[e[3]]["name"] == dst_name or code.defs[e[3]]["owner"] == dst_name]
    sure = [e for e in hits if e[4] == "proved"]
    if sure and goal and len(sure) == len(hits) and not any(e[3] in ids for e in sure):
        y = code.defs[sure[0][3]]
        bad.append(f"the call at {call} goes to {y['path']}:{y['start']}, not to {to}")
    return "name", bad


def thin(code: Code, a: dict) -> dict | None:
    """The function of which these lines show only the signature. A signature proves that it exists, and not what it does."""
    y = next((y for y in code.around(a["code"], a["a"]) if y["kind"] in ("function", "method")), None)
    if not y or y["end"] - y["start"] < 2 or a["a"] < y["start"]:
        return None
    lines = code.lines(a["code"])
    n = y["start"]
    while n < min(y["end"], y["start"] + 16) and not re.search(r"(?:[{:]|=>)\s*(?://.*|#.*)?$", lines[n - 1]):
        n += 1
    return y if a["b"] <= n else None


_WORD = re.compile(r"^\s*(?://|#(?!include|define|if|endif|\[)|\*|/\*|--\s|<!--)")


def comments(code: Code, path: str) -> set[int]:
    """The lines of a file that are a comment or a docstring. They say what somebody meant, and not what runs."""
    memo = code.__dict__.setdefault("_comments", {})
    if path in memo:
        return memo[path]
    out: set[int] = set()
    inside = ""
    for n, line in enumerate(code.lines(path), 1):
        s = line.strip()
        if inside:
            out.add(n)
            if inside in s:
                inside = ""
        elif _WORD.match(line):
            out.add(n)
            if s.startswith("/*") and "*/" not in s:
                inside = "*/"
        elif path.endswith((".py", ".pyi")) and (m := re.match(r"[rRuU]?(\"\"\"|\'\'\')", s)):
            out.add(n)
            if m[1] not in s[m.end() :]:
                inside = m[1]
    memo[path] = out
    return out


_REASON = re.compile(r"\b(?:because|so that|in order to|to avoid|to prevent)\b")
_SWEEP = re.compile(r"\b(?:only|never|always|nothing|nobody|no other|not any other|cannot)\b", re.IGNORECASE)


def doubts(code: Code, b: dict, w: str) -> list[tuple[str, str, str, str]]:
    """Statements that were often wrong when a reader opened the code: what only a comment or a document says, a reason that nothing gives, and a claim about all of the code."""
    out = []
    cites, text = [a for a in b.get("code", []) if not a.get("value")], b["text"]
    rules = bool(re.match(r"rules|run and test|words|to change", b["section"], re.IGNORECASE)) or "Conflict" in text
    said = [(a["code"], n) for a in cites for n in range(a["a"], a["b"] + 1) if code.lines(a["code"])[n - 1].strip()]
    told = all(n in comments(code, p) for p, n in said)
    if cites and told and not rules:
        out.append(("warning", "only-comment", w, "its proof is only a comment or a docstring"))
    elif not cites and not rules and re.match(r"what happens|state|keep in mind", b["section"], re.IGNORECASE):
        out.append(("warning", "only-document", w, "its proof is only a document"))
    why = any(n in comments(code, p) for p, n in said) or any(re.search(r"because|so that|in order|avoid|prevent|since|therefore|to ", x) for x in b.get("docs", []))
    if (m := _REASON.search(text)) and not why:
        out.append(("warning", "reason", w, f"{m[0]!r}: no comment or document in its proof gives the reason"))
    if not rules and (m := _SWEEP.search(re.sub(r"`[^`]*`", "", text))) and not re.search(rf"\b{m[0]}\b", " ".join([*(a["quote"] for a in cites), *b.get("docs", [])]), re.IGNORECASE):
        out.append(("warning", "sweeping", w, m[0]))
    return out


COMMON = 70  # files. A name that is in more of them says nothing.


def forms(name: str) -> re.Pattern:
    """A name as code, configuration, and documents write it: page_sections, pageSections, PageSections, page-sections."""
    words = [w for w in re.split(r"[_\-\s]+|(?<=[a-z0-9])(?=[A-Z])", name) if w]
    if len(words) < 2 or not re.fullmatch(r"[\w-]+", name):
        return re.compile(rf"(?<![\w]){re.escape(name)}(?![\w])")
    return re.compile("(?<![A-Za-z])" + "[_-]?".join(f"[{w[0].lower()}{w[0].upper()}]{re.escape(w[1:])}" if w[0].isalpha() else re.escape(w) for w in words) + "(?![a-z])")


def places(code: Code, name: str) -> list[tuple[str, int, int]]:
    """Each file with a name, the number of lines that have it, and the first one. Code first, then settings, tests, and documents."""
    memo = code.__dict__.setdefault("_texts", {})
    pat, stem = forms(name), re.split(r"[_\-\s]+|(?<=[a-z0-9])(?=[A-Z])", name)[0].lower()
    order = {"source": 0, "example": 1, "config": 1, "test": 2}
    out = []
    first = re.split(r"[_\-\s]+|(?<=[a-z0-9])(?=[A-Z])", name)[0]
    for p in code.holding(first, stem, stem.capitalize(), stem.upper(), first[:1].lower() + first[1:], first[:1].upper() + first[1:]):
        kind = code.files.get(p, {}).get("k", "doc")
        if kind == "generated":
            continue
        if p not in memo:
            memo[p] = code.read(p)
        if stem in memo[p].lower() and (hits := list(pat.finditer(memo[p]))):
            out.append((order.get(kind, 3), -len(hits), p, memo[p][: hits[0].start()].count("\n") + 1))
    return [(p, -n, line) for _, n, p, line in sorted(out)]


def recipe(code: Code, b: dict, w: str) -> list[tuple[str, str, str, str]]:
    """A row of To change it names one that exists. The files that have its name, and that the row does not cite, are places to look at."""
    heads = [h.strip().lower() for h in b.get("heads") or []]
    if "like" not in heads or heads.index("like") >= len(b["cells"]):
        return [("warning", "like", w, "a row of To change it has no column Like, with the name of one that exists")]
    names = [m.strip("/ ") for m in re.findall(r"`([^`]+)`", b["cells"][heads.index("like")])] or [m.strip("/ ") for m in re.findall(r"[\w./-]{4,}", b["cells"][heads.index("like")])][:1]
    cited = {a["code"] for a in b.get("code", [])}
    shown = " ".join(b["cells"])
    found: list[tuple[str, int, int]] = []
    for name in names[:2]:
        rows = places(code, name) if len(name) > 2 else []
        if len(rows) > COMMON:
            return [("warning", "like", w, f"`{name}` is in {len(rows)} files. Take one with a name of its own")]
        found += rows
    open_ = [(p, n, line) for p, n, line in dict.fromkeys(found) if p not in cited and p not in shown and PurePosixPath(p).name not in shown]
    near = [x for x in open_ if code.files.get(x[0], {}).get("k") in ("source", "config", "example", "test")]
    if not found and names:
        return [("warning", "like", w, f"`{names[0]}` is nowhere in this repository")]
    rest = len(open_) - len(near[:9])
    return [("warning", "also-in", w, f"`{', '.join(names[:2])}` is also in " + ", ".join(f"{p}:{line}" for p, _, line in near[:9]) + (f", and {rest} more files" if rest > 0 else ""))] if near else []


def check(d: Path, code: Code, brief: list[dict]) -> list[tuple[str, str, str, str]]:
    E: list[tuple[str, str, str, str]] = []
    for x in check_outline(d, code):
        E.append(("error", "outline", "outline.json", x))
    if (d / "notes.md").exists():
        E.extend(("warning", "notes", "notes.md", message) for message in notes(d, code)[1])
    try:
        parts = [x["name"] for x in outline(d).get("parts", []) if isinstance(x, dict) and x.get("name")]
        home = part_of(outline(d), code)
    except Exception:
        parts, home = [], {}
    flows = 0
    rows: set[str] = set()
    for b in brief:
        w = f"line {b['line']}"
        if b["kind"] == "heading":
            continue
        cites = [a for a in b.get("code", []) if not a.get("value")]
        if b.get("cells") and b["cells"][0]:
            rows.add(re.sub(r"[*`]", "", b["cells"][0]).strip())
        for a in cites:
            n = a["b"] - a["a"] + 1
            if n > TOO_WIDE:
                E.append(("error", "wide", w, f"{a['code']}:{a['a']}-{a['b']} is {n} lines. Cite the few lines that show it"))
            elif n > WIDE:
                E.append(("warning", "wide", w, f"{a['code']}:{a['a']}-{a['b']} is {n} lines"))
        loose = re.sub(r"`[^`]*`", "", b["step"]["text"] if b.get("step") else b.get("rich", "") if b["kind"] == "sentence" else "")
        if re.search(r"->|~>|→|⇢", loose) or (b.get("step") and re.match(r"\s*(?:->|~>|→|⇢)", b["step"]["text"])):
            E.append(("error", "arrow", w, "an arrow is one step, with both names in code marks: 1. Part `function` -> Part `function`: text. [call -> target]"))
        if b.get("step"):
            flows += 1
            how, bad = step(code, b)
            b["how"] = how
            E += [("error", "arrow", w, x) for x in bad]
            for side, cite in ((b["step"]["a"], b["step"].get("call")), (b["step"]["b"], b["step"].get("to"))):
                name = re.sub(r"[*()]", "", side).strip()
                if name and parts and name not in parts and not re.search(r"user|agent|browser|client|os|external|outside|library", name, re.IGNORECASE):
                    E.append(("warning", "part", w, f"{name!r} is not a part in outline.json"))
                elif name in parts and cite and (a := anchor(code, cite)) and home.get(a["code"], name) != name:
                    E.append(("warning", "part", w, f"{a['code']} is in the part {home[a['code']]!r}, not {name!r}"))
        if b["kind"] in ("sentence", "pointer") and (cites or b.get("docs")):
            advice = bool(re.match(r"to change|run and test|rules", b["section"], re.IGNORECASE))  # it points to a place, and does not say what the place does
            E += _names(code, b, w, advice)
            E += doubts(code, b, w)
            if b.get("cells") and re.match(r"to change", b["section"], re.IGNORECASE):
                found = recipe(code, b, w)
                E += [x for x in found if x not in E and not (x[1] == "like" and "no column" in x[3] and any(y[1] == "like" and "no column" in y[3] for y in E))]
            solid = [a for a in cites if not thin(code, a)]
            if b.get("step") and b["step"].get("to"):
                call = anchor(code, b["step"]["call"])
                solid = [a for a in solid if a != call]
            told = " ".join(a["quote"] for a in cites)
            shown = b.get("step") is None and (re.search(r"\bdefault|parameter|argument|returns?\b|takes?\b|accepts?\b", b["text"], re.IGNORECASE) and re.search(r"\d|->|:|=", told))
            if cites and not solid and not b.get("docs") and not advice and not shown:
                y = thin(code, cites[-1])
                E.append(("error", "signature", w, "its citation shows only " + (f"the signature of `{y['name']}`. Cite the lines in {y['path']}:{y['start']}-{y['end']} that do this" if y else "the call. Cite also the lines of the target that do this")))
    for x in parts:
        if x not in rows:
            E.append(("error", "part", "The parts", f"no row of the table is {x!r}"))
    if not flows:
        E.append(("error", "flow", "What happens when", "no step has an arrow, so the page shows no flow"))
    return E


def _names(code: Code, b: dict, w: str, advice: bool) -> list[tuple[str, str, str, str]]:
    """A name in code marks must be real, and the cited lines must hold it."""
    said = " ".join(a["quote"] for a in b.get("code", [])) + " " + " ".join(b.get("docs", []))
    near = {x for a in b.get("code", []) for y in [*code.around(a["code"], a["a"]), *code.around(a["code"], a["b"])] for x in (y["name"], y["owner"])}
    near |= {x for a in b.get("code", []) for x in re.split(r"[/.\-]", a["code"])}
    have = set(re.findall(r"[A-Za-z_][\w]*", said)) | near
    loose = said.replace("-", "_")
    out = []
    away: list[str] = []
    for mark in re.findall(r"`([^`]+)`", b.get("rich", "")):
        flat = mark.replace("-", "_")
        ids = [x for x in re.findall(r"[A-Za-z_][\w]*", flat.lstrip("_") if mark.startswith("-") else mark) if len(x) > 2]
        if not ids or mark.strip() in ("--help", "--version") or mark.strip() in said or flat.strip("_") in loose:
            continue
        unknown = [x for x in ids if x not in have and not code.knows(x)]
        one = not re.search(r"\s", mark.strip())
        if unknown and (one or any("_" in x or re.search(r"[a-z][A-Z]", x) for x in unknown)):
            out.append(("error", "symbol", w, f"`{mark}`: {next((x for x in unknown if one or '_' in x or re.search(r'[a-z][A-Z]', x)), unknown[0])!r} is nowhere in this repository"))
        elif one and _last(mark) not in have and not re.search(r"[/*<>{}]", mark) and (re.search(r"[_A-Z]|::|\.", mark) or code.by_name.get(_last(mark))):
            away.append(mark)
    if away:
        out.append(("warning" if advice else "error", "symbol", w, f"not in the cited lines: {', '.join(f'`{x}`' for x in away[:4])}. Cite also the lines where it is, or do not name it"))
    return out


def arrows(brief: list[dict]) -> dict[str, int]:
    out: dict[str, int] = {}
    for b in brief:
        if b.get("step") and b.get("how"):
            out[b["how"]] = out.get(b["how"], 0) + 1
    return out


def spread(brief: list[dict]) -> dict[str, list[tuple[int, int]]]:
    """The cited lines of each file, joined."""
    raw: dict[str, list[tuple[int, int]]] = {}
    for b in brief:
        for a in (a for a in b.get("code", []) if not a.get("value")):
            raw.setdefault(a["code"], []).append((a["a"], a["b"]))
    out = {}
    for p, xs in raw.items():
        xs.sort()
        done = [xs[0]]
        for a, b in xs[1:]:
            if a <= done[-1][1] + 1:
                done[-1] = (done[-1][0], max(b, done[-1][1]))
            else:
                done.append((a, b))
        out[p] = done
    return out

