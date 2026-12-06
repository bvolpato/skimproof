"""Deterministic checks. They prove form, not meaning; verify.py covers meaning."""

from __future__ import annotations

import ast
import json
import operator
import re
from dataclasses import dataclass
from pathlib import Path

from . import codecheck
from .bundle import expand, figure_text, load, load_blind, load_ledger, only
from .figures import svg_text
from .ocr import numbers
from .text import norm

# A step of a flow: 1. Part `function` -> Part `function`: what happens. [call -> target]
STEP = re.compile(r"^(?P<a>[^`]*?)\s*`(?P<s>[^`]+)`\s*(?P<arrow>->|~>|→|⇢)\s*(?P<b>[^`]*?)\s*`(?P<t>[^`]+)`\s*:?\s*(?P<text>.*)$")
TIERS = ("must", "should", "could")
TYPES = ("claim", "evidence", "mechanism", "definition", "caveat", "action", "example", "context", "conflict", "derived")
ROLES = ("evidence", "interpretational", "organizational", "representational", "decorative")
USES = ("inline", "fold", "drop")
REASONS = ("boilerplate", "duplicate", "restates", "known", "detail", "navigation", "example", "transition", "caption")
PROSE = ("para", "item", "quote", "row", "code", "caption")

HEDGES: dict[str, tuple[str, ...]] = {
    "lower bound": ("at least", "or more", "more than", "over ", "minimum of", "no less than"),
    "upper bound": ("up to", "at most", "or less", "less than", "fewer than", "under ", "maximum of", "no more than"),
    "approximate": ("about", "around", "approximately", "roughly", "nearly", "almost", "some ", "~", "close to"),
    "partial": ("so far", "to date", "not yet", "as of", "still", "currently", "until"),
    "modality": ("may ", "might", "could", "can ", "should", "likely", "possibl", "probabl", "appear", "suggest", "expect", "plan", "aim", "envision", "hope"),
    "scope": ("experimental", "synthetic", "simulated", "preliminary", "in our", "in this", "only", "prototype", "pilot", "for example"),
    "frequency": ("typically", "often", "usually", "most ", "generally", "sometimes", "average", "median", "in some", "many "),
}
NUMERIC_HEDGES = ("lower bound", "upper bound", "approximate", "partial")
NEGATION = re.compile(r"\b(?:not|no|never|cannot|can't|doesn't|don't|isn't|aren't|won't|without|neither|nor|none|unless|except|however|but|limitation|caveat|unfortunately|fails?|failed)\b", re.IGNORECASE)
PRESCRIBE = re.compile(r"\b(?:should|must|need to|needs to|recommend\w*|have to|has to|ought to|required?)\b", re.IGNORECASE)
UNIVERSAL = re.compile(r"\b(?:all|every|always|never|any|none|each|entirely|completely|guarantees?|proves?|ensures?)\b", re.IGNORECASE)
PAST = re.compile(r"\b(?:was|were|had|did|found|showed|reached|grew|rose|fell|took|came|went|got|gave|beat|held|kept|sent|saw|won|lost|tested|measured|observed|used|ran|reported|improved|reduced|increased)\b", re.IGNORECASE)


@dataclass
class Issue:
    level: str
    code: str
    where: str
    text: str

    def __str__(self) -> str:
        return f"{self.level.upper():7} {self.code:18} {self.where}: {self.text}"


# ---------------------------------------------------------------- brief parsing

_ONE = r"(?:u\d+[a-z]?|f\d+|s?\d+(?:-s?\d+)?)"
_CITE = re.compile(rf"\[({_ONE}(?:[ ,]+{_ONE})*)\]\s*$")
# In a repository, a citation can also be lines of a file, and a step has an arrow between two of them.
_PLACE = r"[^\s\[\],`]*[^\s\[\],`:]:\d+(?:-\d+)?"
_ANY = rf"(?:{_ONE}|{_PLACE}|->|~>)"
_CITE_CODE = re.compile(rf"(?:(?<=\s)|^)\[({_ANY}(?:,? +{_ANY})*)\]\s*$")
_DRAW = re.compile(r"^!\[([^\]]*)\]\(([\w.-]+\.svg)\)\s*(?:\[([^\]]*)\])?\s*$")
_FIG = re.compile(r"^!\[[^\]]*\]\((f\d+)\)(?:\s*(.*))?$")


def plain(text: str) -> str:
    """Without bold and code marks. They are layout, so they do not change what a sentence claims."""
    return re.sub(r"`([^`]+)`", r"\1", re.sub(r"\*\*(.+?)\*\*", r"\1", text))


def _cited(line: str, code: bool) -> tuple[str, list[str]]:
    """The text, and the citations at its end. In a repository they can be in several brackets: [12 40-42] [src/a.rs:10]."""
    if not code:
        c = _CITE.search(line)
        return (line[: c.start()].strip(), re.split(r"[ ,]+", c[1])) if c else (line, [])
    cites: list[str] = []
    while (c := _CITE_CODE.search(line)) and not (cites and re.fullmatch(r"\d+(?:,\s*\d+)+", c[1])):  # [0, 100] before a citation is an interval
        cites = re.split(r"[ ,]+", c[1]) + cites
        line = line[: c.start()].rstrip()
    return line, cites


def _cells(line: str) -> list[str]:
    """The cells of a table row. A pipe in code or after a backslash is text."""
    hide = re.sub(r"`[^`]*`|\\\|", lambda m: m[0].replace("|", "\x00"), line.strip().strip("|"))
    return [c.replace("\\\x00", "|").replace("\x00", "|").strip() for c in hide.split("|")]


def parse_brief(text: str, places: bool = False) -> list[dict]:
    """One sentence per line, with citations at the end. Figures are ![reading](f03) on their own line.

    With places, a citation can be lines of a file. ## is a section and ### is a topic in it. A row of a Markdown table is one statement, with its citations after the last cell.
    """
    out: list[dict] = []
    section = topic = ""
    heads: list[str] | None = None
    table = 0
    code: dict | None = None
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if line.startswith("```"):
            if code is None:
                body, cites = _cited(line, places)
                code = {"kind": "code", "text": "", "lang": body.strip("` "), "cites": cites, "section": section, "topic": topic, "line": n}
            else:
                out.append(code)
                code = None
            continue
        if code is not None:
            code["text"] += ("\n" if code["text"] else "") + raw
            continue
        if not line or line.startswith("<!--"):
            continue
        if re.match(r"#\s", line) and not section:
            continue  # the title; the page shows it
        if not line.startswith("|"):
            heads = None
        if line.startswith("#"):
            deep = line.startswith("###")
            title = line.lstrip("# ").strip()
            section, topic = (section, title) if deep else (title, "")
            out.append({"kind": "heading", "text": title, "level": 3 if deep else 2, "line": n})
            continue
        if line.startswith("|"):
            body, cites = _cited(line.rstrip("| "), places)
            row = _cells(body if cites else line)
            if heads is None:
                heads, table = row, n
            elif not all(re.fullmatch(r":?-+:?", x) for x in row if x) or not any(row):
                # A cell can have its own citations. They count for the row.
                if places:
                    pairs = [_cited(x, True) for x in row]
                    row, cites = [x for x, _ in pairs], [c for _, cs in pairs for c in cs] + cites
                row = (row + [""] * len(heads))[: max(len(heads), len([x for x in row if x]))]
                said = [f"{h}: {x}" if h else x for h, x in zip(heads + [""] * len(row), row, strict=False) if x]
                out.append({"kind": "sentence", "text": plain("; ".join(said)), "rich": "; ".join(said), "cells": row, "heads": [x for x in heads], "table": table,
                            "cites": cites, "section": section, "topic": topic, "line": n, "bullet": False})
            continue
        g = _DRAW.match(line)
        if g:
            out.append({"kind": "sentence", "draw": g[2], "text": plain(g[1]), "rich": g[1], "cites": _cited(line, places)[1], "section": section, "topic": topic, "line": n, "bullet": False})
            continue
        f = _FIG.match(line)
        if f:
            out.append({"kind": "figure", "fig": f[1], "text": re.match(r"^!\[([^\]]*)\]", line)[1], "rest": _cited(f[2] or "", places)[0].strip(), "section": section, "topic": topic, "line": n})
            continue
        body, cites = _cited(line, places)
        bullet = bool(re.match(r"[-*] |\d+[.)] ", body))
        numbered = bool(re.match(r"\d+[.)] ", body))
        body = re.sub(r"^(?:[-*]|\d+[.)]) ", "", body)
        low = section.lower()
        kind = "recall" if low == "check yourself" else "pointer" if low in ("read the source", "read the source for") else "sentence"
        out.append({"kind": kind,
                    "text": plain(body), "rich": body, "cites": cites, "section": section, "topic": topic, "line": n, "bullet": bullet, "numbered": numbered})
        if places and bullet and (m := STEP.match(body)):
            out[-1]["step"] = {**m.groupdict(), **_ends(out[-1]["cites"])}
    if code is not None:  # no closing fence: all lines after it are code, and the checks must see them
        out.append(code)
    return out


def _ends(cites: list[str]) -> dict[str, str]:
    """The call and the target of a step: [src/a.rs:10 -> src/b.rs:20]."""
    at = next((i for i, c in enumerate(cites) if c in ("->", "~>")), None)
    if at is None:
        return {}
    before, after = [c for c in cites[:at] if ":" in c], [c for c in cites[at + 1 :] if ":" in c]
    return {"call": before[-1], "to": after[0]} if before and after else {}


ANAPHOR = re.compile(r"(?:It|Its|This|These|They|Their|That|Those|Such|Both|The (?:flag|option|feature|value|default|specified|argument|file|process|command|tool|same|latter|former))\b")
_LABELS = (("caveat", re.compile(r"^(?:\*\*)?keep in mind:(?:\*\*)?\s*", re.IGNORECASE)), ("conflict", re.compile(r"^(?:\*\*)?(?:conflict|pages disagree|documents disagree):(?:\*\*)?\s*", re.IGNORECASE)))


def load_brief(d: Path, src: dict) -> tuple[list[dict], dict]:
    """The brief and its ledger. A brief can cite source sentences directly, and then it needs no ledger file."""
    brief, L = resolve((d / "brief.md").read_text(encoding="utf-8"), load_ledger(d), src)
    for b in brief:
        if b.get("draw"):
            p = d / b["draw"]
            data = p.read_bytes() if p.exists() else b""
            b["drawn"] = svg_text(data)
            b["draw_error"] = "no such file" if not data else "a drawing must not have scripts, links, or outside files" if re.search(rb"<script|<foreignObject|\son\w+\s*=|(?:href|src)\s*=(?!\s*[\"']?#)|url\((?!\s*[\"']?#)|@import", data, re.IGNORECASE) else ""
    return brief, L


def resolve(text: str, L: dict, src: dict) -> tuple[list[dict], dict]:
    brief = parse_brief(text, places=bool(src.get("code")))
    number = {int(s["id"][1:]): s["id"] for s in src["sentences"]}
    L = {**L, "units": list(L.get("units", [])), "figures": list(L.get("figures", []))}
    by = {s["id"]: s for s in src["sentences"]}
    figs = {f["id"]: f for f in src["figures"]}
    direct = False
    order = [s["id"] for s in src["sentences"] if s["kind"] != "heading"]
    spot = {s: i for i, s in enumerate(order)}

    def lead_in(sid: str) -> str:
        """The sentence before one that starts with "It" or "This flag": without it, the quote does not say what it is about."""
        i = spot.get(sid, 0)
        before = by[order[i - 1]] if i else {}
        same = before.get("doc") == by[sid].get("doc") and before.get("under") == by[sid].get("under") and before.get("kind") not in ("row", "code") and len(before.get("text", "").split()) > 3
        return before["id"] if i and same and by[sid]["kind"] not in ("row", "code") and ANAPHOR.match(by[sid]["text"]) else ""

    for b in brief:
        raw = [c for c in b.get("cites", []) if not re.fullmatch(r"u\d+[a-z]?", c)]
        if not raw:
            continue
        direct = True
        anchors: list[dict] = []
        lost: list[str] = []
        for c in raw:
            if c in ("->", "~>"):
                continue
            if ":" in c and src.get("code"):
                if (code := src.get("code")) and (at := codecheck.anchor(code, c)):
                    anchors += [at] if at not in anchors else []
                else:
                    lost.append(codecheck.why_lost(code, c) if code else c)
                continue
            if c.startswith("f"):
                (anchors if c in figs else lost).append({"fig": c, "layer": "vision", "quote": "", "reading": "structure"} if c in figs else c)
                continue
            a, _, z = c.replace("s", "").partition("-")
            if z and int(z) < int(a):
                lost.append(c)
                continue
            for n in range(int(a), int(z or a) + 1):
                if n in number:
                    sid = number[n]
                    for x in (lead_in(sid), sid):
                        if x and x not in [y.get("s") for y in anchors]:
                            anchors.append({"s": x, "quote": by[x]["text"]})
                else:
                    lost.append(str(n))
        kind = "claim"
        for t, pattern in _LABELS:
            first = b["cells"][0] if b.get("cells") else b.get("rich", b["text"])
            if pattern.match(first):
                kind = t
                # The label becomes a tag, so the rest of the line starts the sentence.
                rest = re.sub(r"^(\**)([a-z])(?=[a-z]* )", lambda m: m[1] + m[2].upper(), pattern.sub("", first))
                if b.get("cells"):
                    b["cells"][0] = rest
                    said = [f"{h}: {x}" if h else x for h, x in zip(b["heads"] + [""] * len(b["cells"]), b["cells"], strict=False) if x]
                    b["rich"], b["text"] = "; ".join(said), plain("; ".join(said))
                else:
                    b["rich"] = rest
                    b["text"] = plain(b["rich"])
        uid = f"q{b['line']}"
        L["units"].append({"id": uid, "tier": "could", "type": kind, "text": b["text"], "anchors": anchors, "auto": True, "lost": lost})
        b["cites"] = [uid, *(c for c in b["cites"] if re.fullmatch(r"u\d+[a-z]?", c))]
        if src.get("code"):
            extra = codecheck.values(src["code"], anchors) + (codecheck.wiring(src["code"], b["step"]) if (b.get("step") or {}).get("arrow") in ("~>", "⇢") else [])
            anchors += [a for a in extra if not any(a["code"] == y.get("code") and y["a"] <= a["a"] <= y["b"] for y in anchors)]
            b["code"] = [a for a in anchors if a.get("code")]
            b["docs"] = [a["quote"] for a in anchors if a.get("s")]
    L["quick"] = direct and all(u.get("auto") for u in L["units"])
    if L["quick"]:
        known = {f["id"] for f in L["figures"]}
        for i, b in enumerate(brief):
            if b["kind"] == "figure" and b["fig"] in figs and b["fig"] not in known:
                known.add(b["fig"])
                near = [c for j in (i - 1, i + 1, i - 2, i + 2) if 0 <= j < len(brief) for c in brief[j].get("cites", []) if c.startswith("q")]
                L["figures"].append({"id": b["fig"], "role": "auto", "use": "inline", "reason": "", "links": near[:1]})
        for fid, f in figs.items():
            if fid not in known:
                t = figure_text(f)
                L["figures"].append({"id": fid, "role": "auto", "use": "fold", "reason": t.get("caption") or t.get("alt") or "", "links": []})
        L.setdefault("title", next((x[1].strip() for x in [re.match(r"#\s+(.+)", line) for line in text.splitlines()] if x), ""))
    return brief, L


# ---------------------------------------------------------------- evidence

def evidence(u: dict, src: dict, code: bool = True) -> str:
    return " ".join(a.get("quote", "") for a in u.get("anchors", []) if code or not a.get("code"))


def context(units: dict | list[dict], src: dict, width: int = 2) -> str:
    """The sentences around the anchors, each one time, in source order."""
    if "_by" not in src:
        src["_order"] = [s["id"] for s in src["sentences"]]
        src["_at"] = {s: i for i, s in enumerate(src["_order"])}
        src["_by"] = {s["id"]: s for s in src["sentences"]}
    order, by = src["_order"], src["_by"]
    keep: set[str] = set()
    for u in [units] if isinstance(units, dict) else units:
        for a in u.get("anchors", []):
            if a.get("s") in by:
                i = src["_at"][a["s"]]
                # Never across documents: the neighbor of a first sentence is not the last one of another text.
                keep.update(x for x in order[max(0, i - width) : i + width + 1] if by[x].get("doc") == by[a["s"]].get("doc"))
    return " ".join(by[k]["text"] for k in sorted(keep, key=src["_at"].get))


def _has(group: str, s: str) -> str:
    """The first qualifier of the group in s, or an empty string."""
    s = f" {s.lower()} "
    for w in HEDGES[group]:
        lead = r"(?<![a-z])(?<!at )" if w == "most " else r"(?<![a-z])" if w[0].isalpha() else ""
        if re.search(lead + re.escape(w), s):
            return w.strip()
    if group == "lower bound" and re.search(r"\d%?\+", s):
        return "+"
    return ""


def _hedged_number(group: str, quote: str, sentence: str) -> bool:
    """True when the quote bounds a number that the sentence uses."""
    q = re.sub(r"(\d[\d,.]*%?)\+", r"at least \1", quote.lower())
    for w in HEDGES[group]:
        # "over TLS 1.2" is not a bound, so "over" and "under" need the number right after them.
        gap = r"\s+(?:a\s+)?" if w.strip() in ("over", "under") else r"\s+(?:\w+\s+){0,2}?"
        for m in re.finditer(r"(?<![a-z])" * w[0].isalpha() + re.escape(w.strip()) + gap + r"([\d][\d,.]*\d|\d)", q):
            if _nums(m[1]) & _nums(sentence):
                return True
    return False


WORDNUM = dict(zip(["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"], map(str, range(13)), strict=False)) | dict(zip(["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"], map(str, range(20, 100, 10)), strict=True))


def _nums(s: str, words: bool = False) -> set[str]:
    """Digits in s. With words, also number words: use that for evidence, so that "three" allows "3"."""
    out = {re.sub(r"[A-Za-z%]+$", "", n) for n in numbers(s)}
    if words:
        out |= {WORDNUM[w] for w in re.findall(r"[a-z]+", s.lower()) if w in WORDNUM}
    return {n for n in out if n}


_SCALE = {"thousand", "million", "billion", "trillion"}
_UNIT_WORDS = {
    "%": "% percent", "points": "points pp", "thousand": "thousand", "million": "million", "billion": "billion", "trillion": "trillion",
    "KB": "kb", "MB": "mb", "GB": "gb", "TB": "tb", "PB": "pb", "KiB": "kib", "MiB": "mib", "GiB": "gib", "TiB": "tib",
    "ns": "ns nanosecond nanoseconds", "µs": "µs us microsecond microseconds", "ms": "ms millisecond milliseconds", "s": "s sec secs second seconds",
    "min": "min mins minute minutes", "h": "h hr hrs hour hours", "days": "day days", "weeks": "week weeks", "months": "month months", "years": "year years",
}
_UNIT_OF = {w: k for k, ws in _UNIT_WORDS.items() for w in ws.split()}
_MEASURE = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)(?:(%)|[ \u00a0-]?(percentage points?|" + "|".join(sorted((re.escape(w) for w in _UNIT_OF if w != "%"), key=len, reverse=True)) + r")\b|(k|K|M|B|bn)\b)", re.IGNORECASE)
_SHORT = {"k": "thousand", "M": "million", "B": "billion", "bn": "billion"}


def _units(s: str) -> dict[str, set[str]]:
    """The units right after each number, for units that are easy to change by mistake."""
    out: dict[str, set[str]] = {}
    for m in _MEASURE.finditer(s):
        word = (m[2] or m[3] or "").lower()
        unit = "points" if word.startswith("percentage") else _UNIT_OF.get(word) or _SHORT.get(m[4] or "") or _SHORT.get((m[4] or "").lower(), "")
        for n in _nums(m[1]):
            if unit:
                out.setdefault(n, set()).add(unit)
    return out


def _words(s: str) -> set[str]:
    """Number words of three or more, as digits. One and two are also plain words."""
    return {WORDNUM[w] for w in re.findall(r"[a-z]+", s.lower()) if w in WORDNUM} - {"0", "1", "2"}


def _command(line: str) -> str:
    """A line of code without a prompt and without a comment at its end."""
    return re.sub(r"\s+#\s.*$", "", re.sub(r"^\s*[$>%]\s+", "", norm(line))).strip()


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.USub: operator.neg}


def calc(expr: str) -> float:
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        raise ValueError("only numbers and + - * / are allowed")

    return float(ev(ast.parse(expr, mode="eval")))


# ---------------------------------------------------------------- ledger

def check_ledger(L: dict, src: dict, blind: dict | None = None) -> list[Issue]:
    E: list[Issue] = []
    def err(c, w, t):
        return E.append(Issue("error", c, w, t))
    def warn(c, w, t):
        return E.append(Issue("warning", c, w, t))
    sents = {s["id"]: s for s in src["sentences"]}
    figs = {f["id"]: f for f in src["figures"]}
    units = {u.get("id", "?"): u for u in L.get("units", [])}
    if len(units) != len(L.get("units", [])):
        err("duplicate-id", "units", "two units have the same id")
    used: set[str] = set()
    for uid, u in units.items():
        if u.get("tier") not in TIERS:
            err("tier", uid, f"tier must be one of {', '.join(TIERS)}")
        if u.get("type") not in TYPES:
            err("type", uid, f"type must be one of {', '.join(TYPES)}")
        if not u.get("text"):
            err("text", uid, "a unit needs a standalone restatement in text")
        if not u.get("anchors"):
            err("anchor", uid, "a unit needs at least one anchor")
        for a in u.get("anchors", []):
            q = norm(a.get("quote", ""))
            if a.get("s"):
                if a["s"] not in sents:
                    err("anchor", uid, f"no sentence {a['s']}")
                    continue
                used.add(a["s"])
                whole = norm(sents[a["s"]]["text"])
                if not q or q not in whole:
                    err("anchor", uid, f"quote is not verbatim in {a['s']}: {q[:60]!r}")
                elif len(q.split()) < 4 and q != whole:
                    warn("thin-quote", uid, f"quote in {a['s']} is under 4 words. Quote the whole sentence.")
                elif sents[a["s"]]["kind"] != "code" and len(q) < 0.5 * len(whole) and NEGATION.search(whole.replace(q, "")) and not NEGATION.search(q):
                    warn("clipped-quote", uid, f"the part of {a['s']} outside the quote contains a limit or negation")
            elif a.get("fig"):
                f = figs.get(a["fig"])
                if not f:
                    err("anchor", uid, f"no figure {a['fig']}")
                    continue
                layer = a.get("layer", "")
                texts = figure_text(f)
                if layer == "vision":
                    if a.get("reading") not in ("printed", "estimated", "structure"):
                        err("vision-reading", uid, "a vision anchor needs reading: printed, estimated, or structure")
                    if a.get("reading") == "printed":
                        loose = " ".join(norm(t) for t in texts.values())
                        lost = {n for n in _nums(q)} - _nums(loose)
                        if lost and any(k.startswith(("ocr", "svg")) for k in texts):
                            warn("unconfirmed-print", uid, f"no text layer of {a['fig']} contains {', '.join(sorted(lost))}. Look at the image again.")
                    if a.get("reading") == "estimated" and not re.search(r"about|approx|roughly|around|~", u.get("text", ""), re.IGNORECASE):
                        err("estimated-value", uid, "a value read off an axis must be stated as approximate")
                elif layer not in texts:
                    err("anchor", uid, f"{a['fig']} has no layer {layer!r}. Layers: {', '.join(texts) or 'none'}, or vision")
                elif not q or q not in norm(texts[layer]):
                    err("anchor", uid, f"quote is not verbatim in {a['fig']} {layer}")
                elif layer.startswith("ocr"):
                    bad = {re.sub(r"\D+$", "", x) for x in f.get("ocr_disagreement", [])} & _nums(q)
                    if bad:
                        warn("ocr-disagreement", uid, f"OCR engines disagree on {', '.join(sorted(bad))} in {a['fig']}. Look at the image.")
        if u.get("type") == "derived":
            try:
                got = calc(u["derived"]["expr"])
                want = float(re.sub(r"[^\d.+-]", "", str(u["derived"]["value"])) or "nan")
                if not any(abs(got * k - want) <= max(0.51, 0.01 * abs(want)) for k in (1, 100)):
                    err("derived", uid, f"{u['derived']['expr']} = {got:g}, not {u['derived']['value']}")
                inputs = _nums(" ".join([evidence(u, src)] + [evidence(units[x], src) for x in u.get("depends", []) if x in units]))
                lost = _nums(u["derived"]["expr"]) - inputs - {"100", "1000", "60", "3600", "24", "7", "12", "365"}
                if lost:
                    err("derived", uid, f"inputs {', '.join(sorted(lost))} are not in its anchors or in depends")
            except (KeyError, ValueError, SyntaxError, ZeroDivisionError) as e:
                err("derived", uid, f"bad derived field: {e}")
        for rel in ("supports", "limits", "depends", "contradicts"):
            for t in u.get(rel, []):
                if t not in units:
                    err("link", uid, f"{rel} points to a missing unit {t}")
        for t in u.get("shows", []):
            if t not in figs:
                err("link", uid, f"shows points to a missing figure {t}")
        if u.get("type") == "caveat" and not u.get("limits"):
            err("caveat-target", uid, "a caveat needs limits: the units that it limits")
        if u.get("type") == "conflict" and len(u.get("anchors", [])) < 2:
            err("conflict-anchors", uid, "a conflict needs two anchors: the two places that disagree")
        if u.get("type") == "evidence" and not u.get("supports"):
            warn("evidence-target", uid, "evidence should name what it supports")
        ev, t = norm(evidence(u, src)), norm(u.get("text", ""))
        if u.get("type") != "derived" and not any(a.get("layer") == "vision" for a in u.get("anchors", [])):
            extra = _nums(t) - _nums(ev, words=True) - _nums(norm(context(u, src)), words=True)
            if extra:
                err("unit-number", uid, f"text has {', '.join(sorted(extra))}, which is not in the quote or next to it")
    offs: dict[str, dict] = {}
    for i, w in enumerate(L.get("writeoffs", [])):
        where = f"writeoff {i + 1}"
        reason = w.get("reason", "")
        kind, _, target = reason.partition(":")
        if kind not in REASONS:
            err("writeoff-reason", where, f"reason must start with one of {', '.join(REASONS)}")
        if kind in ("restates", "duplicate") and target and target.strip() not in units and not (kind == "duplicate" and target.strip() in sents):
            err("writeoff-reason", where, f"{target.strip()} is not a unit")
        if kind == "restates" and not target:
            err("writeoff-reason", where, "restates needs a unit, for example restates:u03")
        for s in expand(w.get("ids", [])):
            if s not in sents:
                err("writeoff-id", where, f"no sentence {s}")
                continue
            offs[s] = w
            text = sents[s]["text"]
            if kind not in ("restates", "duplicate", "boilerplate", "navigation", "caption") and sents[s]["kind"] != "code" and (NEGATION.search(text) or any(_has(g, text) for g in ("scope", "partial"))) and not w.get("checked"):
                warn("risky-writeoff", s, f"a limit or negation is written off as {kind}: {text[:80]!r}. Keep it, or set checked: true.")
    for sid in sorted(used & set(offs)):
        err("double-booked", sid, "a unit uses this sentence, and a write-off says that it was left out")
    for sid, s in sents.items():
        if s["kind"] in PROSE and sid not in used and sid not in offs:
            err("unaccounted", sid, s["text"][:90])
    F = {f.get("id"): f for f in L.get("figures", [])}
    for fid, f in figs.items():
        e = F.get(fid)
        if not e:
            err("unaccounted-figure", fid, "every figure needs an entry, even a decorative one")
            continue
        if e.get("role") not in ROLES:
            err("figure-role", fid, f"role must be one of {', '.join(ROLES)}")
        if e.get("use") not in USES:
            err("figure-use", fid, f"use must be one of {', '.join(USES)}")
        if not e.get("reason"):
            err("figure-reason", fid, "say why the figure is used this way")
        if not (blind or {}).get(fid):
            err("figure-reading", fid, "blind.json has no reading of it. Look at the view before you read source.md.")
        if e.get("use") in ("inline", "fold") and not e.get("links"):
            err("figure-links", fid, "a kept figure needs links to units")
        for t in e.get("links", []):
            if t not in units:
                err("link", fid, f"links to a missing unit {t}")
        left = set(f.get("figure_only_numbers", []))
        if e.get("use") == "drop" and e.get("role") == "evidence" and left and not any(a.get("fig") == fid for u in units.values() for a in u.get("anchors", [])):
            warn("dropped-data", fid, f"it has numbers that no sentence contains: {', '.join(sorted(left)[:10])}")
    for where, text in [*((f"conflict {i + 1}", c.get("note", "")) for i, c in enumerate(L.get("conflicts", []))), *((str(k), f.get("reason", "")) for k, f in F.items())]:
        if re.search(r"\bu\d{2,}\b", re.sub(r"\((?:u\d+[a-z]?(?:,| and)?\s*)+\)", "", text)):
            warn("internal-id", where, "the page shows this text, so do not name a unit in it")
    for fid in F:
        if fid not in figs:
            err("figure-id", str(fid), "no such figure in the source")
    return E


# ---------------------------------------------------------------- brief

def check_brief(brief: list[dict], L: dict, src: dict) -> list[Issue]:
    E: list[Issue] = []
    def err(c, w, t):
        return E.append(Issue("error", c, w, t))
    def warn(c, w, t):
        return E.append(Issue("warning", c, w, t))
    units = {u["id"]: u for u in L["units"]}
    figs = {f["id"]: f for f in L.get("figures", [])}
    cited: dict[str, int] = {}
    body = [b for b in brief if b["kind"] in ("sentence", "pointer")]
    homes: dict[str, set[str]] = {}
    for b in brief:
        for c in b.get("cites", []) if b["kind"] != "recall" else []:
            homes.setdefault(c, set()).add(b["section"])
    sents = {s["id"]: s for s in src["sentences"]}
    sfigs = {f["id"]: f for f in src["figures"]}
    if not any(b["kind"] in ("sentence", "code") for b in brief):
        err("empty", "brief", "it has no statement")
    # "RFC 9113" and "HTTP/2" in the title of a document are its name, and not a quantity.
    title = " ".join([src["meta"].get("title") or "", *(x["name"] for x in src["meta"].get("docs", []))])
    names = re.compile(r"\b(?:" + ("|".join(sorted((re.escape(x) for x in set(re.findall(r"\b[A-Z][A-Za-z-]*[/ ]\d+(?:\.\d+)*\b", title))), key=len, reverse=True)) or r"(?!)") + r")(?!\.?\d)")
    pdf = any("pypdfium2" in x.get("extractor", "") for x in (src["meta"], *src["meta"].get("docs", [])))
    for i, b in enumerate(brief):
        if b["kind"] == "figure" and b.get("rest"):
            err("figure-text", f"line {b['line']}", f"text after a figure is not shown. Put it on its own line: {b['rest'][:60]!r}")
        if b["kind"] == "code":
            # An example is useful only if it is exact.
            said = [sents[a["s"]] for c in b["cites"] if c in units for a in units[c].get("anchors", []) if a.get("s") in sents]
            said += [{"kind": "para", "text": a["quote"]} for c in b["cites"] if c in units for a in units[c].get("anchors", []) if a.get("code")]
            if gone := [x for c in b["cites"] if c in units for x in units[c].get("lost", [])]:
                err("unknown-sentence", f"line {b['line']}", f"the source has no {', '.join(gone)}")
            origin = {_command(x) for s in said for x in s["text"].splitlines()}
            # Text that is not a code block can hold a command in a line, and a PDF can lose the ends of lines. A code block must be copied by whole lines, because a lost flag changes a command.
            loose = " ".join(norm(s["text"]) for s in said if pdf or s["kind"] != "code")
            for c in b["cites"]:
                cited.setdefault(c, i)
            lines = [x for x in b["text"].splitlines() if x.strip()]
            lost = [x for x in lines if _command(x) not in origin and norm(x) not in loose]
            if not lost and lines and lines[-1].rstrip().endswith("\\"):
                lost = lines[-1:]
            if not b["cites"]:
                err("uncited", f"line {b['line']}", "a code block needs its unit on the fence, for example ```sh [u07]")
            elif lost:
                err("code", f"line {b['line']}", f"not verbatim in the source: {lost[0].strip()[:70]!r}")
            continue
        if b["kind"] not in ("sentence", "recall", "pointer"):
            continue
        w, t = f"line {b['line']}", norm(b["text"].replace("=>", " "))
        if not b["cites"]:
            err("uncited", w, t[:80])
            continue
        missing = [c for c in b["cites"] if c not in units]
        if missing:
            err("unknown-unit", w, ", ".join(missing))
            continue
        cs = [units[c] for c in b["cites"]]
        gone = [x for u in cs for x in u.get("lost", [])]
        if gone:
            err("unknown-sentence", w, f"the source has no {', '.join(gone)}")
            continue
        if b["kind"] != "recall":
            for c in b["cites"]:
                cited.setdefault(c, i)
        # Words in code are not qualifiers of a claim, so the checks of wording look only at documents.
        ev = norm(" ".join(evidence(u, src, code=False) for u in cs))
        lines = "\n".join(a["quote"] for u in cs for a in u.get("anchors", []) if a.get("code"))
        own = norm(" ".join("" if u.get("auto") else u["text"] for u in cs))
        allowed = _nums(ev, words=True) | (_nums(norm(lines), words=True) | codecheck.numbers(lines) if lines else set()) | {n for u in cs if u.get("type") == "derived" for n in _nums(str(u["derived"].get("value", "")))}
        for u in cs:
            if any(a.get("layer") == "vision" for a in u.get("anchors", [])):
                seen = {n for a in u["anchors"] if a.get("layer") == "vision" for t_ in figure_text(sfigs[a["fig"]]).values() for n in _nums(t_)} if u.get("auto") and all(a.get("fig") in sfigs for a in u["anchors"] if a.get("fig")) else set()
                if u.get("auto") and _nums(t) - allowed - seen:
                    warn("figure-number", w, f"{', '.join(sorted(_nums(t) - allowed - seen))} is in no text of the figure. Look at the image again.")
                allowed |= _nums(u["text"])
        if b.get("draw_error"):
            err("drawing", w, f"{b['draw']}: {b['draw_error']}")
        if b.get("draw"):
            drawn_text = " ".join(b.get("drawn", []))
            off = _nums(names.sub("", drawn_text)) - allowed
            if lines:
                off -= ({"0", "1", "2"} - set(_units(drawn_text))) | _nums(" ".join(re.findall(r"\b[A-Za-z_]+\d\w*", drawn_text)))
            if off:
                err("drawing", w, f"{b['draw']} shows {', '.join(sorted(off))}, which is not in the cited quotes")
        extra = _nums(names.sub("", t)) - allowed
        if lines:  # a count of things that the lines show, and digits in a name such as `sha256`
            extra -= ({"0", "1", "2"} - set(_units(t))) | _nums(" ".join(re.findall(r"\b[A-Za-z_]+\d\w*", t)))
        near = _nums(norm(context(cs, src)), words=True)
        if extra - near:
            err("number", w, f"{', '.join(sorted(extra - near))} is not in the cited quotes")
        elif extra:
            err("number", w, f"{', '.join(sorted(extra))} is next to the cited quote, not in it. Widen the quote.")
        mine, theirs, quoted = _units(t), _units(ev), _nums(ev)  # a number in an image has no quote
        for n, us in mine.items():
            off = us - theirs.get(n, set())
            if n in quoted and off and not any(u.get("type") == "derived" for u in cs) and (theirs.get(n) or off & _SCALE):
                err("unit", w, f"{n} {'/'.join(sorted(off))} is {n} {'/'.join(sorted(theirs.get(n) or {'alone'}))} in the cited quotes")
        for x in codecheck.times(t, lines) if lines else []:
            err("unit", w, x)
        if words := _words(t) - {x for x in _words(ev)} - {x for x in allowed}:
            warn("number-word", w, f"{', '.join(sorted(words))} as a word is not in the cited quotes")
        lost = []
        for g in HEDGES:
            if g in NUMERIC_HEDGES and _hedged_number(g, ev, t) and not _has(g, t):
                err("hedge", w, f"the source bounds a number with {_has(g, ev)!r} and the sentence does not")
            elif g in ("scope", "partial", "modality", "frequency") and not _has(g, t):
                lost += [f"{_has(g, norm(evidence(u, src, code=False)))!r} " + (f"[{next((int(a['s'][1:]) for a in u.get('anchors', []) if a.get('s') and _has(g, norm(a['quote']))), '')}]" if u.get("auto") else f"({u['id']})") for u in cs if (u.get("auto") or u["tier"] != "could") and u.get("type") != "derived" and _has(g, norm(evidence(u, src, code=False)))]
        if lost:
            warn("hedge", w, f"qualifiers in the quotes and not in the sentence: {', '.join(lost[:4])}. Keep the ones that change the meaning.")
        if not lines and any(u["type"] == "caveat" for u in cs) and NEGATION.search(ev) and not NEGATION.search(t) and not re.search(r"\bun\w+|\bin(?:complete|conclusive)|\black\w*|only\b", t, re.IGNORECASE):
            warn("negation", w, "the cited caveat is negative and the sentence is not")
        if lines:
            pass  # code says what happens, and not how strongly
        elif PRESCRIBE.search(t) and not PRESCRIBE.search(ev):
            warn("scope-drift", w, "the sentence recommends or requires, and the quote only describes")
        if not lines and UNIVERSAL.search(t) and not UNIVERSAL.search(ev) and not UNIVERSAL.search(own):
            warn("scope-drift", w, f"universal word {UNIVERSAL.search(t)[0]!r} is not in the quote")
        if not lines and PAST.search(ev) and not PAST.search(t) and any(u["type"] == "evidence" for u in cs) and not re.search(r"\w+ed\b", t):
            warn("scope-drift", w, "the quote reports a past result and the sentence states a general fact")
        if b["kind"] == "sentence" and not b.get("cells") and (len(t.split()) > 45 or len(b["cites"]) > 6):
            warn("dense", w, f"{len(t.split())} words, {len(b['cites'])} units. Split it.")
    for uid, u in units.items():
        if u["tier"] == "must" and uid not in cited:
            err("dropped-must", uid, u["text"][:90])
    # A limit that applies to a cited unit has to be near it, not only in a late section.
    for uid, u in units.items():
        if u["type"] != "caveat" or uid not in cited:
            continue
        for target in u.get("limits", []):
            if target in cited and u["tier"] == "must":
                first = brief[cited[target]]["section"]
                if first not in homes[uid] and abs(cited[uid] - cited[target]) > 6:
                    warn("far-caveat", uid, f"it limits {target} in section {first!r} but appears only in {', '.join(sorted(homes[uid]))!r}")
    placed = {b["fig"]: i for i, b in enumerate(brief) if b["kind"] == "figure"}
    for fid, i in placed.items():
        e = figs.get(fid)
        if not e:
            err("figure", fid, "the brief shows a figure that is not in the ledger")
            continue
        if e.get("use") != "inline":
            err("figure", fid, f"the brief shows it, but the ledger says {e.get('use')}")
        near = {c for j in range(max(0, i - 3), min(len(brief), i + 3)) for c in brief[j].get("cites", [])}
        if not near & set(e.get("links", [])):
            err("figure-far", fid, "place it next to a sentence that cites one of its linked units")
        if not brief[i]["text"]:
            warn("figure-text", fid, "say what to see in the figure, in the brackets")
    for fid, e in figs.items():
        if e.get("use") == "inline" and fid not in placed:
            err("figure", fid, "the ledger says inline, but the brief does not show it")
    bold = [x for b in body for x in re.findall(r"\*\*(.+?)\*\*", b.get("rich", ""))]
    words = sum(len(b["text"].split()) for b in body)
    if words and sum(len(x.split()) for x in bold) > 0.15 * words:
        warn("emphasis", "brief", "more than 15% of the words are bold, so nothing stands out")
    for b in body:
        if len(re.findall(r"\*\*", b.get("rich", ""))) % 2:
            warn("emphasis", f"line {b['line']}", "a ** has no partner, so it shows as text")
    for x in bold:
        if len(x.split()) > 10:
            warn("emphasis", "brief", f"bold a few key words, not a clause: {x[:60]!r}")
    budget = L.get("budget_words")
    n = brief_words(brief)
    if budget and n > budget:
        err("budget", "brief", f"{n} words of prose and code, budget {budget}")
    if body and body[0]["section"].lower() not in ("overview", "answer", "bottom line"):
        warn("answer-first", "brief", "start with a section named Overview or Answer")
    return E


def todo(d: Path, part: str = "") -> list[tuple[float, str, str, str]]:
    """Source sentences that no unit and no write-off covers, the riskiest first."""
    src = load(d)
    L = load_ledger(d, part)
    if part:
        src = only(src, set(L.get("docs", [])))
    if not part and (d / "brief.md").exists():
        L = load_brief(d, src)[1]
    used = {a["s"] for u in L.get("units", []) for a in u.get("anchors", []) if a.get("s")}
    used |= {s for w in L.get("writeoffs", []) for s in expand(w.get("ids", []))}
    order = [s for s in src["sentences"] if s["kind"] in PROSE]
    out = []
    for i, s in enumerate(order):
        if s["id"] in used:
            continue
        t = s["text"]
        limit = bool(NEGATION.search(t))
        qual = any(_has(g, t) for g in ("scope", "partial"))
        num = bool(_nums(t))
        score = 2.0 * limit + 1.0 * qual + 1.0 * num + (0.5 if i > len(order) * 2 / 3 else 0) + (0.5 if s["kind"] == "row" else 0)
        why = ", ".join(x for x, y in (("limit", limit), ("qualifier", qual), ("number", num), ("last third", i > len(order) * 2 / 3)) if y)
        out.append((score, s["id"], (s["doc"] + " " if s.get("doc") else "") + why, t))
    return sorted(out, key=lambda x: (-x[0], x[1]))


STRONG = re.compile(r"\b(?:must not|do not|don't|never|not supported|unsupported|deprecated|breaking|security|data loss|only if|except|not yet|cannot|fails?|wrong|bug|risk)\b", re.IGNORECASE)


def risky(d: Path, n: int = 6) -> list[str]:
    """A cheap look at what a quick brief leaves out: the sentences most likely to change a decision."""
    src = load(d)
    if not (d / "brief.md").exists() or not load_brief(d, src)[1].get("quick"):
        return []
    kind = {x["id"]: x["kind"] for x in src["sentences"]}
    # Whole sentences only: a row of a list of settings says "do not" too.
    rows = [x for x in todo(d) if STRONG.search(x[3]) and kind[x[1]] in ("para", "item", "quote") and x[3][:1].isupper() and len(x[3].split()) >= 5 and x[3].rstrip()[-1:] in ".!" and not x[3].startswith("The key words")]
    top = sorted(rows, key=lambda x: (-x[0] - 2 * len(STRONG.findall(x[3])), x[1]))[:n]
    return ["Left out, look one time:", *(f"  [{int(sid[1:])}] {t if len(t) <= 220 else t[:219] + '…'}" for _, sid, _, t in top)] if top else []


def brief_words(brief: list[dict]) -> int:
    """Prose, pointers, and code. Figures, headings, and recall questions do not count."""
    return sum(len((" ".join(b["cells"]) if b.get("cells") else b["text"]).split()) for b in brief if b["kind"] in ("sentence", "pointer", "code") and not b.get("draw"))


def has_ledger(d: Path) -> bool:
    return (d / "ledger.json").exists() or bool(list((d / "ledger.d").glob("*.json")))


def has_verdicts(d: Path) -> bool:
    return (d / "verify.json").exists() or bool(list((d / "verify.d").glob("*.json")))


def run(d: Path, part: str = "") -> list[Issue]:
    """The brief, its ledger if there is one, and the verdicts if an independent reader judged it."""
    from .plan import lost_parts
    from .verify import check_looks, check_verdicts

    src = load(d)
    E = [Issue("error", "missing-part", f"parts/{n}.brief.md", "this reader wrote nothing, so the brief does not have its sentences") for n in lost_parts(d)]
    if has_ledger(d):
        try:
            L = load_ledger(d, part)
            blind = load_blind(d)
        except (json.JSONDecodeError, FileNotFoundError) as e:
            return [Issue("error", "json", part or "ledger.json", str(e))]
        if part:
            # A part answers for its own documents only.
            known = {x["id"] for x in src["meta"].get("docs", [])}
            if not set(L.get("docs", [])) or not set(L["docs"]) <= known:
                return [Issue("error", "part-docs", part, 'a part needs docs, for example "docs": ["d1", "d2"]')]
            return check_ledger(L, only(src, set(L["docs"])), blind)
        E += check_ledger(L, src, blind)
    if not (d / "brief.md").exists():
        return [*E, Issue("error", "missing", "brief.md", "an agent writes it: see task.md")]
    brief, L = load_brief(d, src)
    E += check_brief(brief, L, src)
    if code := src.get("code"):
        E += [Issue(*x) for x in codecheck.check(d, code, brief)]
    # A heading has no citation, so its numbers must be somewhere in the source.
    known = _nums(" ".join(s["text"] for s in src["sentences"]), words=True) | _nums(" ".join(x["name"] for x in src["meta"].get("docs", [])))
    for n, line in enumerate((d / "brief.md").read_text(encoding="utf-8").splitlines(), 1):
        if not src.get("code") and re.match(r"#+\s", line) and (odd := _nums(norm(line)) - known):
            E.append(Issue("warning", "heading", f"line {n}", f"{', '.join(sorted(odd))} is not in the source, and a heading has no citation"))
    try:
        E += check_looks(d, brief, L, src)
    except ValueError as e:
        E.append(Issue("error", "json", "check.json", str(e)))
    if not has_verdicts(d):
        return E
    try:
        return E + check_verdicts(d, brief, L, src)
    except ValueError as e:
        return [*E, Issue("error", "json", "verify.d", str(e))]


def stats(d: Path) -> dict:
    src = load(d)
    out: dict = {"source_words": src["meta"]["words"], "sentences": len(src["sentences"]), "figures": len(src["figures"])}
    L = load_brief(d, src)[1] if (d / "brief.md").exists() else load_ledger(d)
    if L["units"]:
        order = [s["id"] for s in src["sentences"] if s["kind"] in PROSE]
        anch = {a["s"] for u in L["units"] for a in u.get("anchors", []) if a.get("s")}
        third = max(1, len(order) // 3)
        out["units"] = {t: sum(u.get("tier") == t for u in L["units"]) for t in TIERS}
        for x in src["meta"].get("docs", []):
            ids = [s["id"] for s in src["sentences"] if s["kind"] in PROSE and s["doc"] == x["id"]]
            out.setdefault("kept_sentence_share_by_document", {})[x["name"]] = round(sum(i in anch for i in ids) / max(1, len(ids)), 2)
        out["kept_sentence_share_by_third"] = [round(sum(s in anch for s in part) / max(1, len(part)), 2) for part in (order[:third], order[third : 2 * third], order[2 * third :])]
        out["writeoffs"] = {}
        for w in L.get("writeoffs", []):
            k = w.get("reason", "").split(":")[0]
            out["writeoffs"][k] = out["writeoffs"].get(k, 0) + len(expand(w.get("ids", [])))
        out["figure_use"] = {u: sum(f.get("use") == u for f in L.get("figures", [])) for u in USES}
    if (d / "brief.md").exists():
        b = parse_brief((d / "brief.md").read_text(encoding="utf-8"), places=bool(src.get("code")))
        n = brief_words(b)
        out["brief_words"] = n
        out["ratio"] = round(n / max(1, src["meta"]["words"]), 3)
    return out
