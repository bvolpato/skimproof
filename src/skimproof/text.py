"""Markdown to blocks and blocks to sentences, with stable IDs."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from markdown_it import MarkdownIt

FIGURE_URL = "https://skimproof.invalid/"
_ABBR = r"(?:e\.g|i\.e|etc|vs|cf|al|Fig|Figs|Eq|Sec|No|Dr|Mr|Mrs|Ms|Prof|St|approx|Inc|Ltd|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec|U\.S|a\.m|p\.m)"
_SPLIT = re.compile(r"(?<=[.!?])[\"'”’)\]]*\s+(?=[\"'“‘(\[]*[A-Z0-9`$])")


def norm(s: str) -> str:
    """Normalize quotes, dashes, and whitespace so that verbatim checks are not typographic."""
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace(" ", " ").replace("–", "-").replace("—", "-").replace("‑", "-")
    return re.sub(r"\s+", " ", s).strip()


def front_matter(text: str) -> tuple[dict[str, str], str]:
    """Simple front matter: scalar keys, also one level down. Returns it and the text after it."""
    m = re.match(r"\A\ufeff?---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", text, re.DOTALL)
    if not m:
        return {}, text
    out: dict[str, str] = {}
    for line in m[1].splitlines():
        kv = re.match(r"\s*([\w-]+):\s+(.+?)\s*$", line)
        if kv:
            v = kv[2]
            out.setdefault(kv[1].lower(), v[1:-1] if len(v) > 1 and v[0] == v[-1] and v[0] in "\"'" else v)
    return out, text[m.end():]


_NEXT = re.compile(r"^[ \t]*<!--\s*(?:[\w-]+:)?next-doc\s*-->[ \t]*$", re.MULTILINE)


def split_documents(text: str) -> list[str]:
    """A fetch tool can print several documents in one stream, with <!-- next-doc --> between them."""
    return [x.strip() + "\n" for x in _NEXT.split(text) if x.strip()]


def split_sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    out: list[str] = []
    start = 0
    for m in _SPLIT.finditer(text):
        head = text[start : m.start()]
        tail = head.rstrip("\"'”’)]")
        if re.search(rf"\b{_ABBR}\.$", tail) or re.search(r"(?:^|\s)[A-Z]\.$", tail):
            continue
        if re.fullmatch(r"(?:Figure|Fig|Table|Listing|Step|Example)\.?\s+\w{1,3}\.", text[start : m.start()].strip()):
            continue
        piece = text[start : m.end()].strip()
        if piece:
            out.append(piece)
        start = m.end()
    rest = text[start:].strip()
    if rest:
        out.append(rest)
    return out


@dataclass
class Block:
    kind: str  # heading, para, item, quote, code, row, caption, figure
    text: str = ""
    level: int = 0
    lang: str = ""
    figures: list[str] = field(default_factory=list)  # image srcs inside the block, in order
    page: int = 0  # of a PDF


def _inline(tok) -> tuple[str, list[str]]:
    parts: list[str] = []
    figs: list[str] = []
    for c in tok.children or []:
        if c.type in ("text", "code_inline"):
            parts.append(c.content)
        elif c.type in ("softbreak", "hardbreak"):
            parts.append(" ")
        elif c.type == "image":
            figs.append(str(c.attrGet("src") or "") + "\x00" + (c.content or ""))
        elif c.type == "html_inline":
            m = re.match(r"<img\b[^>]*>", c.content, re.IGNORECASE)
            if m:
                figs.append(_img_attr(m[0], "src") + "\x00" + _img_attr(m[0], "alt"))
    return re.sub(r"\s+", " ", "".join(parts)).strip(), figs


def _img_attr(tag: str, name: str) -> str:
    m = re.search(rf"\b{name}\s*=\s*(\"([^\"]*)\"|'([^']*)')", tag, re.IGNORECASE)
    return (m[2] if m and m[2] is not None else (m[3] if m else "")) or ""


def parse_markdown(md: str) -> list[Block]:
    toks = MarkdownIt("commonmark", {"html": True}).enable("table").enable("strikethrough").parse(md)
    blocks: list[Block] = []
    stack: list[str] = []
    header: list[str] = []
    row: list[str] = []
    for i, t in enumerate(toks):
        if t.type.endswith("_open"):
            stack.append(t.type[:-5])
            if t.type == "tr_open":
                row = []
            continue
        if t.type.endswith("_close"):
            if t.type == "tr_close":
                if "thead" in stack:
                    header = row
                elif row:
                    cells = [f"{h}: {c}" if h else c for h, c in zip(header + [""] * len(row), row, strict=False)]
                    blocks.append(Block("row", " | ".join(x for x in cells if x)))
            if stack and stack[-1] == t.type[:-6]:
                stack.pop()
            continue
        if t.type in ("fence", "code_block"):
            blocks.append(Block("code", t.content.rstrip("\n"), lang=(t.info or "").split(" ")[0]))
        elif t.type == "html_block":
            figs = [
                _img_attr(m[0], "src") + "\x00" + _img_attr(m[0], "alt")
                for m in re.finditer(r"<img\b[^>]*>", t.content, re.IGNORECASE)
            ]
            text = re.sub(r"<[^>]+>", " ", re.sub(r"<!--.*?-->", " ", t.content, flags=re.DOTALL))
            text = re.sub(r"\s+", " ", text).strip()
            if figs or text:
                blocks.append(Block("para" if text else "figure", text, figures=figs))
        elif t.type == "inline":
            text, figs = _inline(t)
            if "th" in stack or "td" in stack:
                row.append(text)
                if figs:
                    blocks.append(Block("figure", "", figures=figs))
                continue
            kind = "para"
            level = 0
            if "heading" in stack:
                kind = "heading"
                level = int(toks[i - 1].tag[1])
            elif "list_item" in stack:
                kind = "item"
            elif "blockquote" in stack:
                kind = "quote"
            if text or figs:
                blocks.append(Block(kind if text else "figure", text, level, figures=figs))
    return blocks
