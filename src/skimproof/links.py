"""Candidate figure-to-sentence links. Observable signals only; the agent decides."""

from __future__ import annotations

import math
import re
from collections import Counter

from .bundle import figure_text
from .ocr import numbers

_CUE = re.compile(
    r"\b(figure|fig\.|diagram|chart|graph|plot|table|animation|screenshot|image|illustration|picture|map|below|above|shown|shows?|following|depict\w*|illustrat\w*)\b",
    re.IGNORECASE,
)
_STOP = set(
    ["the", "a", "an", "of", "to", "in", "on", "for", "and", "or", "is", "are", "was", "were", "be", "by", "with", "as", "at", "from", "that", "this", "it", "its", "into", "than", "then", "we", "our", "you", "your", "they", "their", "has", "have", "had", "not", "can", "will", "would", "should", "may", "more", "most", "each", "per", "which", "when", "where", "how", "what"]
)
WEIGHTS = {"mention": 0.30, "caption": 0.25, "content": 0.20, "numbers": 0.15, "near": 0.10}


def toks(s: str) -> list[str]:
    return [w for w in re.findall(r"[a-z][a-z0-9_.+-]{2,}", s.lower()) if w not in _STOP]


def _overlap(a: set[str], b: set[str], idf: dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    def w(s):
        return sum(idf.get(x, 1.0) for x in s)
    return w(a & b) / math.sqrt(w(a) * w(b))


def annotate(src: dict) -> None:
    sents = [s for s in src["sentences"] if s["kind"] != "heading"]
    if not sents:
        return
    order = {s["id"]: i for i, s in enumerate(sents)}
    all_order = {s["id"]: i for i, s in enumerate(src["sentences"])}
    bag = [set(toks(s["text"])) for s in sents]
    df = Counter(t for b in bag for t in b)
    idf = {t: math.log(1 + len(sents) / c) for t, c in df.items()}
    nums = [numbers(s["text"]) for s in sents]
    every_number = set().union(*nums)
    explicit = {}
    for i, s in enumerate(sents):
        for m in re.finditer(r"\b(?:figure|fig\.?)\s*(\d+)", s["text"], re.IGNORECASE):
            explicit.setdefault(int(m[1]), []).append(i)
    for f in src["figures"]:
        lay = figure_text(f)
        cap = set(toks(" ".join(lay.get(k, "") for k in ("caption", "alt", "label", "title"))))
        body_text = " ".join(v for k, v in lay.items() if k.startswith("ocr") or k == "svg")
        body, fnum = set(toks(body_text)), numbers(" ".join(lay.values()))
        strong = {n for n in fnum if len(n.strip("%")) > 1 or "%" in n}
        pos = all_order.get(f["after"], 0)
        num_label = re.search(r"\b(?:figure|fig\.?)\s*(\d+)", lay.get("caption", ""), re.IGNORECASE)
        named = set(explicit.get(int(num_label[1]), [])) if num_label else set()
        rows = []
        for i, s in enumerate(sents):
            gap = abs(all_order[s["id"]] - pos)
            near = math.exp(-gap / 4)
            cue = 1.0 if i in named else (near if gap <= 4 and _CUE.search(s["text"]) else 0.0)
            shared = len(nums[i] & strong)
            parts = {
                "mention": cue,
                "caption": _overlap(cap, bag[i], idf),
                "content": _overlap(body, bag[i], idf),
                "numbers": 1 - math.exp(-shared),
                "near": near,
            }
            score = sum(WEIGHTS[k] * v for k, v in parts.items())
            rows.append({"s": s["id"], "score": round(score, 3), "why": {k: round(v, 2) for k, v in parts.items() if v >= 0.05}})
        rows.sort(key=lambda r: (-r["score"], order[r["s"]]))
        f["links"] = [r for r in rows[:6] if r["score"] >= 0.12]
        # A number that only one OCR engine saw is a suspect, not a figure-only fact.
        sure = fnum - set(f.get("ocr_disagreement") or [])
        f["figure_only_numbers"] = sorted(sure - every_number, key=lambda x: (len(x), x))
