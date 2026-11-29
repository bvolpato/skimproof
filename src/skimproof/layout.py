"""Plain text back to blocks: manual pages, RFCs, and PDF pages have no markup, only layout."""

from __future__ import annotations

import re
from collections import Counter

from .text import Block

_CODE = re.compile(
    r"[;{}]\s*(?:/\*.*|//.*)?$"  # ends like C
    r"|^\s*(?:#\s*(?:include|define|undef|if|ifdef|ifndef|endif|else|pragma)\b|//|/\*|\*/)"
    r"|^\s*[\w*&\[\].>()-]+\s*(?:=|\+=|-=|\|=|->|→)\s*[\w&*(\"'\[-]"  # an assignment
    r"|^\s*(?:if|while|for|switch|return)\s*\(.*\)?\s*\{?\s*$|^\s*\}?\s*else\b.{0,40}$|^\s*(?:do|break|continue)\s*[;{]?\s*$"
    r"|^\s*(?:struct|union|enum|static|unsigned|signed|const|int|void|char|long|size_t|__\w+)\s[\w*\s]+[;{(,=]?\s*$"
    r"|^\s*(?:unsigned|signed|const|int|void|char|long|size_t|static)\s[\w\s*]*\w\(.*[,;)]\s*$|\\\s*$"
    r"|^\s*\w+\(.*\)\s*[;{]?\s*$|^\s*\.\.\.\s*$"
    r"|^\s*(?:-{4,}|={4,})|^\s*(?:/\\|\\/|\\\*)\s|^\s*\w+(?:\(.*\))?\s==\s|^\s*(?:EXTENDS|VARIABLES?|CONSTANTS?|ASSUME|THEOREM|INSTANCE|LOCAL|CONSTRAINT|SPECIFICATION|INVARIANTS?|PROPERTY|PROPERTIES)\s+\w"
    r"|^\s*[$#]\s+\w|^\s*(?:def|class|import|fn|func|let|export|sudo|apt|pip|cargo|git|gcc|make)\s\S+.*[^.]$"
)
_BULLET = re.compile(r"^\s*(?:[•·▪◦●○■►✓*–-]|o(?=\s{2})|\(?\d{1,2}[.)])\s+(?=\S)")
_RUNNING = re.compile(r"^\s*(?:RFC \d+\s.*\d{4}|\S.*\[Page \d+\])\s*$")


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def _words(lines: list[str]) -> int:
    return sum(len(x.split()) for x in lines)


def _code(line: str) -> bool:
    """A line of code. A long line of words is prose, also when it starts with a name such as ring->head."""
    return bool(_CODE.search(line)) and not (len(line.split()) >= 9 and not re.search(r"[;{}\\,(]\s*(?:/\*.*|//.*)?$", line))


_ALONE = re.compile(r"^\s*(?:#\s*(?:define|include)\s.*|(?:[\w*]+\s+)+\**\w+\s*\([^.]*\)\s*;)\s*$")  # one line is enough


def _flags(lines: list[str]) -> list[bool]:
    """Which lines are code. A comment that goes over several lines is code to its end."""
    out, inside = [], False
    for i, x in enumerate(lines):
        # A printed listing can forget to close a comment, so look only a few lines ahead.
        starts = bool(re.search(r"/\*(?!.*\*/)", x)) and any("*/" in y for y in lines[i + 1 : i + 12])
        out.append(inside or bool(re.match(r"\s*(?:/\*|//|\*/)", x)) or _code(x))
        inside = starts or inside and "*/" not in x
    return out


def _codeish(lines: list[str]) -> bool:
    hits = sum(_flags(lines))
    return hits >= max(1, 0.45 * len(lines)) and not (len(lines) > 2 and _words(lines) / len(lines) > 9 and hits < 0.7 * len(lines))


def _join(lines: list[str]) -> str:
    out = ""
    for x in (y.strip() for y in lines):
        if out.endswith("‐"):  # a hyphen that only the line break made
            out = out[:-1] + x
        elif re.search(r"[a-z]-$", out) and x[:1].islower():
            out += x
        else:
            out += (" " if out else "") + x
    return re.sub(r"\s+", " ", out)


def _prosey(c: list[str]) -> bool:
    text = " ".join(c)
    marks = len(re.findall(r"[(){}=<>\[\];|&*]", text))
    return not _codeish(c) and (len(c) == 1 or _words(c) / len(c) >= 4) and marks <= max(3, 0.03 * len(text))


def _chunks(text: str) -> list[list[str]]:
    out: list[list[str]] = [[]]
    inside = False
    for line in text.replace("\f", "\n").expandtabs(8).splitlines():
        was = inside
        inside = bool(re.search(r"/\*(?!.*\*/)", line)) or inside and "*/" not in line
        if was:
            out[-1].append(line)
            continue
        if _RUNNING.match(line):
            continue
        if not line.strip():
            out.append([])
        elif out[-1] and _BULLET.match(line) and not _codeish(out[-1]):
            out.append([line])
        else:
            out[-1].append(line)
    return [x for x in out if x]


def reflow(text: str) -> list[Block] | None:
    """The blocks of preformatted text, or None if it is code."""
    chunks = _chunks(text)
    if not chunks or _words(text.splitlines()) < 25:
        return None
    prose = [c for c in chunks if _prosey(c)]
    if not any(_words(c) >= 12 and re.search(r"[.!?:][)\"']*$", c[-1].strip()) for c in prose):
        return None
    lead = 0
    for c in chunks:
        if c not in prose:
            break
        lead += _words(c)
    total = sum(_words(c) for c in chunks)
    if sum(_words(c) for c in prose) < 0.5 * total and lead < 20:
        return None
    # Plain paragraphs have one indent. What starts further left is a heading, and what starts further right belongs to a list.
    plain = [c for c in prose if not _BULLET.match(c[0]) and len({_indent(x) for x in c}) == 1 and (len(c) > 1 or _words(c) > 8)]
    base = Counter(_indent(c[0]) for c in plain for _ in range(len(c))).most_common(1)[0][0] if plain else 0
    if not plain:
        tagged = [_indent(c[1]) for c in prose if len(c) > 2 and _indent(c[0]) < _indent(c[1])]
        base = min(tagged) if tagged else 0
    split: list[list[str]] = []
    for c in chunks:
        short = len(c[0].split()) <= 9 and not re.search(r"[.;:,]$", c[0].strip()) and not re.search(r"\S\s{4,}\S", c[0].strip())
        if len(c) > 1 and short and _indent(c[0]) < base and _indent(c[1]) >= base:
            split += [c[:1], c[1:]]
        else:
            split.append(c)
    out: list[Block] = []
    for c in split:
        text_ = _join(c)
        if len(c) == 1 and _indent(c[0]) < base and len(text_.split()) <= 9 and not re.search(r"[.;:,]$", text_) and not re.search(r"\S\s{4,}\S", c[0].strip()):
            out.append(Block("heading", text_, 3))
        elif _codeish(c) or not (len(c) == 1 or _words(c) / len(c) >= 2.5):
            left = min(_indent(x) for x in c)
            code = "\n".join(x[left:].rstrip() for x in c)
            if out and out[-1].kind == "code" and _codeish(c):
                out[-1].text += "\n\n" + code
            else:
                out.append(Block("code", code))
        elif _BULLET.match(c[0]):
            out.append(Block("item", _BULLET.sub("", text_, count=1)))
        else:
            out.append(Block("item" if len(c) > 1 and _indent(c[0]) < _indent(c[1]) and len(c[0].split()) <= 8 else "para", text_))
    return out


def unwrap(blocks: list[Block]) -> list[Block]:
    out: list[Block] = []
    for b in blocks:
        got = reflow(b.text) if b.kind == "code" and not b.lang and not b.figures else None
        out += got or [b]
    return out


_SECTION = re.compile(r"^((?:\d{1,2}(?:\.\d{1,2}){0,3})|[A-Z](?:\.\d{1,2}){1,3})\.?\s+(?=\S)")
_ENTRY = re.compile(r"(?:(?:\s?\.){2,}|\s|,\s*)(?:[ivxl]{1,6}|\d{1,4}(?:[–-]\d{1,4})?)$")


def _plain(text: str) -> str:
    """pdfium marks a hyphen at the end of a line with U+FFFE. The rest of the text says if it belongs to the word."""
    if "\ufffe" not in text:
        return text
    known = Counter(re.findall(r"[A-Za-z]+(?:-[A-Za-z]+)*", text))
    return re.sub(r"([A-Za-z]+)\ufffe([A-Za-z]+)", lambda m: f"{m[1]}-{m[2]}" if known[f"{m[1]}-{m[2]}"] > known[m[1] + m[2]] else m[1] + m[2], text).replace("\ufffe", "-")


def _offsets(pages: list[list[str]]) -> set[int]:
    """How far the printed page numbers are from the pages of the file."""
    seen: Counter = Counter()
    for n, lines in enumerate(pages, 1):
        for x in {*lines[:1], *lines[-1:]}:
            for d in re.findall(r"^\s*(\d{1,4})\b|\b(\d{1,4})\s*$", x):
                seen[n - int(d[0] or d[1])] += 1
    # Front matter and parts can have their own numbers.
    return {k for k, c in seen.items() if c >= max(3, 0.02 * len(pages))}


def pdf_blocks(pages: list[str]) -> list[Block]:
    """Headings, paragraphs, and code from the text lines of PDF pages. Every line goes somewhere, except page numbers and running titles."""
    pages = _plain("\x1e".join(x.replace("\x1e", " ").replace("\f", "\n") for x in pages)).split("\x1e")
    split = [[x.rstrip() for x in text.splitlines() if x.strip()] for text in pages]
    edge = Counter(re.sub(r"\d+", "#", x.strip()) for lines in split for x in {*lines[:2], *lines[-2:]})
    shifts = _offsets(split)
    rows: list[tuple[int, str]] = []
    nav: dict[int, list[str]] = {}
    for n, lines in enumerate(split, 1):
        kept = []
        for i, x in enumerate(lines):
            if i < 2 or i >= len(lines) - 2:
                s = x.strip()
                number = re.search(r"^(\d{1,4})\b(?!\.\d)|\b(\d{1,4})$", s) if i == 0 or i == len(lines) - 1 else None
                own = number and len(s.split()) <= 12 and n - int(number[1] or number[2]) in shifts
                own = own or i == 0 and number and len(pages) > 20 and re.sub(r"[\d\W]+", "", s).isupper() and len(s.split()) <= 12
                often = len(pages) > 3 and (i == 0 or i == len(lines) - 1) and edge[re.sub(r"\d+", "#", s)] > max(2, min(len(pages) / 2, 12)) and re.search(r"\d", s) and not re.match(r"(?:Chapter|Appendix|Part)\b", s) or len(pages) > 3 and edge[re.sub(r"\d+", "#", s)] > len(pages) / 2
                if own or often or re.fullmatch(r"(?:page\s*)?(?:\d{1,4}|[ivxl]{1,6})(?:\s*(?:of|/)\s*\d+)?", s, re.IGNORECASE):
                    continue
            kept.append(x)
        # A list of contents, of figures, or an index is not text to brief.
        at_end = len(pages) > 20 and (n <= 0.1 * len(pages) or n >= 0.9 * len(pages))
        if at_end and len(kept) > 8 and sum(bool(_ENTRY.search(x.strip())) for x in kept) >= 0.45 * len(kept):
            nav[n] = kept
            rows.append((n, ""))
            continue
        rows += [(n, x) for x in kept]
    widths = sorted(len(x) for _, x in rows if x)
    full = widths[int(len(widths) * 0.8)] if widths else 80
    out: list[Block] = []
    para: list[str] = []
    start = 1

    def close() -> None:
        nonlocal para
        if para:
            text = _join(para)
            bullet = _BULLET.match(para[0])
            out.append(Block("item" if bullet else "para", _BULLET.sub("", text, count=1) if bullet else text, page=start))
        para = []

    i = 0
    last: tuple = ()
    chapters = sum(bool(re.fullmatch(r"(?:Chapter|Appendix)\s+(?:\d{1,2}|[A-Z])\.?", x.strip(), re.IGNORECASE)) for _, x in rows) > 2
    is_code = _flags([r[1] for r in rows])
    if len(rows) > 1 and len(rows[0][1].split()) <= 12 and len(rows[0][1]) < 0.7 * full < len(rows[1][1]) and not re.search(r"[.;,:]$", rows[0][1].strip()):
        out.append(Block("heading", rows[0][1].strip(), 1, page=rows[0][0]))
        i = 1
    while i < len(rows):
        n, x = rows[i]
        s = x.strip()
        run = i
        while run < len(rows):
            y = rows[run][1]
            short = len(y.split()) <= 5 and len(y) < 0.6 * full and not re.search(r"[.:]$", y.strip())
            goes_on = run > i and re.search(r"[,(\\|&=+]\s*$", rows[run - 1][1]) and len(y.split()) <= 9
            if not (is_code[run] or goes_on or run > i and short and run + 1 < len(rows) and is_code[run + 1]):
                break
            run += 1
        if run - i >= 2 or run > i and _ALONE.match(x):
            close()
            block = [r[1] for r in rows[i:run]]
            left = min(_indent(r) for r in block)
            out.append(Block("code", "\n".join(r[left:] for r in block), page=n))
            i = run
            continue
        if n in nav and not s:
            close()
            out.append(Block("nav", "\n".join(nav[n]), page=n))
            i += 1
            continue
        part = re.fullmatch(r"(?:Chapter|Appendix|Part)\s+(?:\d{1,2}|[A-Z]|[IVX]{1,5})\.?", s, re.IGNORECASE)
        if part and (i == 0 or rows[i - 1][0] != n):
            close()
            title, j = [], i + 1
            while j < len(rows) and rows[j][0] == n and len(rows[j][1].split()) <= 9 and len(" ".join(title)) < 70 and not re.search(r"[.;,]$", rows[j][1].strip()) and len(rows[j][1]) < 0.75 * full and not (title and _SECTION.match(rows[j][1].strip())):
                title.append(rows[j][1].strip())
                j += 1
            out.append(Block("heading", " ".join([s, *title]), 2, page=n))
            number = re.search(r"\d+", s)
            last = (int(number[0]),) if number and not s.lower().startswith("part") else last
            i = j
            continue
        head = _SECTION.match(s)
        if head and len(s.split()) <= 12 and len(s) < 0.85 * full and not re.search(r"[.;,:]$", s) and re.search(r"[A-Za-z]{3}", s[head.end():]) and (s[head.end()].isupper() or "." in head[1]):
            at = tuple(int(x) if x.isdigit() else ord(x) for x in head[1].split("."))
            at = at[:-1] if len(at) == 2 and at[1] == 0 else at
            # Numbers of sections go up. A dotted number can skip some, a plain one cannot: "75 Arlington Street" is not a section.
            if at > last and (len(at) > 1 and at[0] - (last[0] if last else 0) <= 3 or len(at) == 1 and at[0] == (last[0] if last else 0) + 1 and (not chapters or len(s) < 0.5 * full)):
                close()
                out.append(Block("heading", s, 1 + min(3, max(2, len(at)) if chapters else len(at) + 1), page=n))
                last = at
                i += 1
                continue
        if _BULLET.match(x) and len(s.split()) > 1:
            close()
        if not para:
            start = n
        para.append(x)
        ends = re.search(r"[.:?!][\"'”’)]*$", s)
        if ends and (len(x) < 0.85 * full or i + 1 < len(rows) and rows[i + 1][0] == n and _indent(rows[i + 1][1]) > _indent(x) + 1):
            close()
        i += 1
    close()
    return out


def pdf_boxes(textpage) -> list[tuple[float, float, float, float, str]]:
    """The lines of a page with their places: top, bottom, left, right, text. Empty if a line has no place."""
    n = textpage.count_chars()
    text = textpage.get_text_range(0, n) if n else ""
    found: list[tuple[float, float, float, float, str]] = []  # top, bottom, left, right, text
    at = 0
    for line in text.replace("\r\n", "\n").split("\n"):
        start = text.find(line, at) if line else at
        boxes = [b for b in (_box(textpage, i) for i, c in enumerate(line, start) if not c.isspace()) if b]
        at = start + len(line)
        if line.strip() and boxes:
            found.append((max(b[3] for b in boxes), min(b[1] for b in boxes), min(b[0] for b in boxes), max(b[2] for b in boxes), line.strip()))
        elif line.strip():
            return []
    return found


def figure_band(textpage, caption: str, height: float) -> tuple[float, float] | None:
    """The top and the bottom of a figure that stands above its caption. None if the page does not show where it starts."""
    lines = sorted(pdf_boxes(textpage), key=lambda x: -x[0])
    at = next((i for i, x in enumerate(lines) if x[4].strip()[:14] == caption[:14]), None)
    if at is None:
        return None
    left, right = min(x[2] for x in lines), max(x[3] for x in lines)
    wide = lambda x: x[3] - x[2] > 0.82 * (right - left) and len(x[4].split()) >= 7 and x[2] < left + 0.12 * (right - left)  # noqa: E731
    top = height
    for x in lines[:at]:  # body text above the figure, or the running title
        if wide(x) or x is lines[0] and x[0] > 0.75 * height and not x[4].startswith("module") and len(x[4].split()) <= 12:
            top = x[1] - 2
    low = lines[at][1]
    for x in lines[at + 1 :]:  # the rest of the caption
        if low - x[0] > 6 or wide(x) and not re.search(r"^\s*[a-z(]", x[4]):
            break
        low = x[1]
    return (top, low - 6) if top - low > 40 else None


def pdf_lines(textpage, width: float) -> str:
    """The lines of a page from top to bottom, with their indents. A page with columns keeps the order of the file."""
    found = pdf_boxes(textpage)
    if not found:
        return ""
    found.sort(key=lambda x: -x[0])
    rows: list[list[tuple]] = []
    for f in found:
        mid = (f[0] + f[1]) / 2
        for row in rows[-3:]:
            if row[0][1] <= mid <= row[0][0]:
                row.append(f)
                break
        else:
            rows.append([f])
    beside = sum(len(r) > 1 and any(x[2] > 0.45 * width and len(x[4].split()) >= 3 for x in r) and any(x[3] < 0.6 * width and len(x[4].split()) >= 3 for x in r) for r in rows)
    if beside > 0.15 * len(rows):
        return ""
    left = min(f[2] for f in found)
    size = sorted((f[3] - f[2]) / max(1, len(f[4])) for f in found)[len(found) // 2] or 5
    out = []
    for r in rows:
        r.sort(key=lambda x: x[2])
        out.append(" " * round((r[0][2] - left) / size) + " ".join(x[4] for x in r))
    return "\n".join(out)


def _box(textpage, i: int):
    try:
        return textpage.get_charbox(i)
    except Exception:
        return None
