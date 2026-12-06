"""One self-contained reading page."""

from __future__ import annotations

import base64
import datetime as dt
import html
import io
import json
import re
from importlib import resources
from pathlib import Path
from urllib.parse import quote

from . import codepage
from .bundle import expand, load, load_verdicts
from .checks import PROSE, brief_words, load_brief
from .codecheck import step as prove

WPM = 238  # mean silent reading rate for adult English non-fiction, Brysbaert 2019
e = html.escape


def _asset(name: str) -> str:
    return resources.files("skimproof").joinpath("assets", name).read_text(encoding="utf-8")


def _img(d: Path, f: dict, embed: bool) -> str:
    """The best still form of a figure. A reader enlarges it, so small text in a diagram must survive."""
    native = f.get("native") or {}
    sharp = native.get("path") and native.get("mime") in ("image/png", "image/jpeg", "image/webp") and f.get("state", "").startswith(("static", "wide"))
    rel = native["path"] if sharp else f["view"]
    if not embed:
        return rel
    from PIL import Image

    im = Image.open(d / rel)
    k = min(1.0, 6000 / im.width, (2_600_000 / (im.width * im.height)) ** 0.5)
    if im.mode not in ("RGB", "L"):
        rgba = im.convert("RGBA")
        im = Image.new("RGB", rgba.size, "white")
        im.paste(rgba, mask=rgba.split()[-1])
    if k < 1:
        im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    png, jpg = io.BytesIO(), io.BytesIO()
    im.convert("RGB").save(png, "PNG", optimize=True)
    im.convert("RGB").save(jpg, "JPEG", quality=86, optimize=True)
    data, mime = (png, "png") if png.tell() <= jpg.tell() * 1.4 else (jpg, "jpeg")
    return f"data:image/{mime};base64," + base64.b64encode(data.getvalue()).decode()


def minutes(words: int) -> str:
    m = words / WPM
    if m >= 90:
        return f"{m / 60:.1f} hours"
    return f"{m:.0f} min" if m >= 3 else f"{m:.1f} min"


def _day(iso: str) -> str:
    if "T" in iso:
        iso = dt.datetime.fromisoformat(iso).astimezone().date().isoformat()
    y, m, day = iso[:10].split("-")
    return f"{int(day)} {'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()[int(m) - 1]} {y}"


def _slug(text: str, seen: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "section"
    s, n = base, 2
    while s in seen:
        s, n = f"{base}-{n}", n + 1
    seen.add(s)
    return s


CUT_NAMES = {
    "detail": "Details", "restates": "Repeats something in the brief", "duplicate": "Repeats itself", "example": "Examples", "known": "Already known to the reader",
    "navigation": "Links and navigation", "boilerplate": "Boilerplate", "caption": "Captions", "transition": "Transitions",
}
CUT_NOUNS = {
    "Details": ("detail", "details"), "Repeats something in the brief": ("repeat of the brief", "repeats of the brief"), "Repeats itself": ("duplicate", "duplicates"), "Examples": ("example", "examples"),
    "Already known to the reader": ("known fact", "known facts"), "Links and navigation": ("link", "links"), "Boilerplate": ("boilerplate sentence", "boilerplate sentences"), "Captions": ("caption", "captions"),
    "Transitions": ("transition", "transitions"), "Kept in the notes, not in the brief": ("note that is not in the brief", "notes that are not in the brief"),
}
TAGS = {
    "caveat": ("Keep in mind", "Something the source does not do, does not support, or has not tested, or a condition that it sets"),
    "conflict": ("Source contradicts itself", "Two places in the source do not agree"),
}
CODE_DOCS = ("Docs and code disagree", "A document says one thing, and the code does another")
ACROSS = ("Documents disagree", "Two of the documents do not agree")
DOUBT = ("Not confirmed", "An independent reader did not find this in the quotes")
VERDICT = {"SUPPORTED": "supported", "NEIGHBOR": "supported by the sentences next to it", "SCOPE": "broader than the source", "UNSUPPORTED": "not supported"}


def _rich(text: str) -> str:
    """Escape, then allow bold and code. Nothing else from a brief becomes markup."""
    out = e(text)
    # A short name with a hyphen stays on one line. "--release" must not become "--" and "release".
    # A long name can break after a dot, a slash, or an underscore, and not in a word.
    out = re.sub(r"`([^`]+)`", lambda m: f'<code{" class=k" if len(m[1]) <= 26 and re.search(r"[-/ ]", m[1]) else ""}>{m[1] if len(m[1]) <= 14 else re.sub(r"((?<=[^&])(?:[/_.]|::)(?=[A-Za-z*]))|(?<=[a-z])(?=[A-Z][a-z])", lambda k: k[0] + "<wbr>", m[1])}</code>', out)
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)


def _and(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


class _Source:
    """What the page needs to know about the documents."""

    def __init__(self, src: dict) -> None:
        self.meta = src["meta"]
        self.code = src.get("code")
        self.hide = bool(self.code) and not self.code.data.get("snippets", True)  # no code on the page, also not from a document
        self.docs = {x["id"]: x for x in src["meta"].get("docs", [])}
        self.figs = {f["id"]: f for f in src["figures"]}
        self.all = {s["id"]: s for s in src["sentences"]}
        self.prose = [s for s in src["sentences"] if s["kind"] in PROSE]
        self.number: dict[str, int] = {}
        size: dict[str, int] = {}
        for s in self.prose:  # A sentence number counts inside its own document.
            k = s.get("doc", "")
            size[k] = self.number[s["id"]] = size.get(k, 0) + 1
        self.size = size

    def doc(self, a: dict) -> str:
        return (self.all.get(a.get("s", "")) or self.figs.get(a.get("fig", "")) or {}).get("doc", "")

    def url(self, doc: str) -> str:
        u = self.docs[doc]["url"] if self.docs else (self.meta.get("url") or "")
        return u if u.startswith("http") else ""

    def link(self, sid: str, text: str = "") -> str:
        s = self.all[sid]
        doc = s.get("doc", "")
        label = f"sentence {self.number[sid]}" if sid in self.number else "a heading" if s["kind"] == "heading" else "the original"
        if self.docs:
            label = f"{self.docs[doc]['name']}, {label}"
        u = self.url(doc)
        if s.get("page"):
            label += f", page {s['page']}"
            if u:  # a PDF viewer opens a page, not a text
                return f'<a href="{e(u.split("#")[0])}#page={s["page"]}">{e(label)}</a>'
        # A bare hyphen ends a prefix in a text fragment, so "--enable-pci" needs %2D.
        frag = quote(" ".join((text or s["text"]).split()[:8]), safe="").replace("-", "%2D")
        tip = f' title="{e("In the section: " + s["under"])}"' if s.get("under") else ""
        return f'<a href="{e(u)}#:~:text={frag}"{tip}>{e(label)}</a>' if u else f"<span{tip}>{e(label)}</span>"

    def note(self, text: str) -> str:
        """A note for a person: IDs become links to the place, and unit IDs go away."""
        def refs(m: re.Match) -> str:
            ids = re.findall(r"[sf]\d+", m[1])
            return " (" + "; ".join(self.link(i) for i in ids if i in self.all) + ")" if any(i in self.all for i in ids) else ""
        out = e(re.sub(r"\s*\((?:u\d+[a-z]?(?:,| and)?\s*)+\)", "", text))
        out = re.sub(r"\s*\(((?:[sf]\d+(?:,| and|-)?\s*)+)\)", refs, out)
        # An ID outside parentheses is also a place or a document, so name it.
        out = re.sub(r"(?<![\w>/#=-])(s\d{4,})(?![\w<])", lambda m: self.link(m[1]) if m[1] in self.all else m[1], out)
        return re.sub(r"(?<![\w>/#=-])(d\d{1,3})(?![\w<-])", lambda m: e(self.docs[m[1]]["name"]) if m[1] in self.docs else m[1], out)


def _quotes(S: _Source, cs: list[dict], verdict: dict | None) -> str:
    rows = []
    for a in (a for u in cs for a in u.get("anchors", [])):
        if a.get("code"):
            rows.append(codepage.snippet(S.code, a))
        elif a.get("s"):
            q, code = a.get("quote", ""), S.all.get(a["s"], {}).get("kind") == "code"
            if code and S.hide:
                rows.append(f"<p>{S.link(a['s'])}</p>")
                continue
            body = f'<pre class="qc">{e(q)}</pre>' if code else f"<q>{e(q)}</q>"
            rows.append(f"<p>{body} {S.link(a['s'], q)}</p>" if not code else f"<div>{body}{S.link(a['s'], q)}</div>")
        else:
            layer = {"svg": "drawn text", "caption": "caption", "alt": "alt text", "vision": "read from the image"}.get(a.get("layer", ""), "text in the image")
            name = S.docs[S.doc(a)]["name"] + ", " if S.docs and S.doc(a) in S.docs else ""
            rows.append(f'<p><q>{e(a.get("quote", ""))}</q> <a href="#{e(a.get("fig", ""))}">{e(name)}figure, {layer}</a></p>')
    rows += [f"<p>{e(u['derived']['expr'])} = {e(str(u['derived']['value']))}</p>" for u in cs if u.get("type") == "derived"]
    if verdict:
        rows.append(f'<p class="v">A reader that opened the code: {e(verdict["code"])}. {e(verdict.get("why", ""))}</p>' if verdict.get("code") else f'<p class="v">An independent reader: {VERDICT.get(verdict["verdict"], verdict["verdict"].lower())}.</p>')
    return f'<div class="src">{"".join(rows)}</div>'


def render(d: Path, out: Path | None = None, embed: bool = True) -> Path:
    from .verify import _items, looked

    src = load(d)
    brief, L = load_brief(d, src)
    S = _Source(src)
    docs, number = S.docs, S.number
    units = {u["id"]: u for u in L["units"]}
    lfig = {f["id"]: f for f in L.get("figures", [])}
    items = _items(brief, L, src)
    given = load_verdicts(d)
    verdicts = {x["line"]: given[x["key"]] for x in items if x["key"] in given}
    seen = {x["line"]: looks[x["key"]] for looks in [looked(d)] for x in items if x["key"] in looks}
    verdicts |= {n: {"verdict": "UNSUPPORTED", "why": x.get("why", ""), "code": x["verdict"]} for n, x in seen.items() if x["verdict"] != "right"}

    if S.code:
        for b in brief:
            if b.get("step"):
                b["how"] = prove(S.code, b)[0]
    cited = {c for b in brief for c in b.get("cites", []) if b["kind"] != "recall"}
    used: set[str] = set()
    ids_seen: set[str] = set()
    sections: list[dict] = []
    flow: list[tuple[str, str, bool]] = []  # html, label, is a list item
    numbered: set[int] = set()  # the items of flow that have a number
    proofs: list[str] = []

    def defer(markup: str) -> str:
        idx = len(proofs)
        proofs.append(markup)
        return f' data-p="{idx}"'

    def close_flow() -> str:
        """Join statements. A run of statements with one label shows the label one time."""
        parts, i = [], 0
        while i < len(flow):
            label = flow[i][1]
            j = i
            while j < len(flow) and flow[j][1] == label and label and not flow[j][2] and not flow[i][2]:
                j += 1
            if j - i > 1:
                tip = next((t for n, t in [*TAGS.values(), ACROSS, CODE_DOCS, DOUBT] if n == label), "")
                parts.append(f'<div class="run"><p class="rl"><span class="tag" title="{e(tip)}">{e(label)}</span></p>' + "".join(h.replace("\x00TAG\x00", "") for h, _, _ in flow[i:j]) + "</div>")
                i = j
                continue
            if flow[i][2]:
                j = i
                while j < len(flow) and flow[j][2] and (j in numbered) == (i in numbered):
                    j += 1
                tag, cls = ("ol", "fl") if S.code and i in numbered else ("ul", "b")
                parts.append(f'<{tag} class="{cls}">' + "".join(f"<li>{h.replace(chr(0) + 'TAG' + chr(0), _tag(lab))}</li>" for h, lab, _ in flow[i:j]) + f"</{tag}>")
                i = j
                continue
            parts.append(flow[i][0].replace("\x00TAG\x00", _tag(label)))
            i += 1
        flow.clear()
        numbered.clear()
        return "".join(parts)

    def _tag(label: str) -> str:
        tip = next((t for n, t in [*TAGS.values(), ACROSS, CODE_DOCS, DOUBT] if n == label), "")
        return f'<span class="tag" title="{e(tip)}">{e(label)}</span> ' if label else ""

    def put(text: str) -> None:
        if not sections:
            sections.append({"id": _slug("brief", ids_seen), "title": "", "html": [], "words": 0, "topics": []})
        sections[-1]["html"].append(text)

    i = 0
    while i < len(brief):
        b = brief[i]
        if b["kind"] not in ("sentence", "pointer") or b.get("cells"):
            put(close_flow()) if flow else None
        if b["kind"] == "heading" and b.get("level", 2) == 3 and sections:
            k = _slug(b["text"], ids_seen)
            sections[-1]["topics"].append((k, b["text"]))
            put(f'<h3 id="{k}">{e(b["text"])}</h3>')
        elif b["kind"] == "heading":
            title_ = "Overview" if b["text"].strip().lower() == "answer" else b["text"]
            sections.append({"id": _slug(title_, ids_seen), "title": title_, "html": [], "words": 0, "topics": []})
        elif b["kind"] in ("sentence", "pointer"):
            group = [b]
            while b.get("cells") and i + 1 < len(brief) and brief[i + 1].get("table") == b["table"]:
                i += 1
                group.append(brief[i])
            rows = []
            for x in group:
                cs = [units[c] for c in x["cites"] if c in units]
                ids = list(dict.fromkeys(a["s"] for u in cs for a in u.get("anchors", []) if a.get("s")))
                used.update(ids)
                n = sum(len(u.get("anchors", [])) for u in cs)
                v = verdicts.get(x["line"])
                kind = next((t for t in TAGS if any(u["type"] == t for u in cs)), "")
                label = TAGS[kind][0] if kind else ""
                if kind == "conflict" and S.code and any(a.get("code") for u in cs for a in u.get("anchors", [])):
                    label = CODE_DOCS[0] if any(a.get("s") for u in cs for a in u.get("anchors", [])) else "Code disagrees with itself"
                elif kind == "conflict" and len({S.doc(a) for u in cs if u["type"] == "conflict" for a in u.get("anchors", [])}) > 1:
                    label = ACROSS[0]
                if v and v["verdict"] in ("SCOPE", "UNSUPPORTED"):
                    label = DOUBT[0]
                froms = [k for k in dict.fromkeys(S.doc(a) for u in cs for a in u.get("anchors", [])) if k]
                tip = f"Show {n} {'place' if S.code else 'quote'}{'s' * (n != 1)}" + (f" from {_and([docs[k]['name'] for k in froms if k in docs][:3])}" + (" and others" if len(froms) > 3 else "") if docs and froms else "")
                attrs = f'data-u="{" ".join(x["cites"])}" data-s="{" ".join(ids)}"'
                if sections:
                    sections[-1]["words"] += len((" ".join(x["cells"]) if x.get("cells") else x["text"]).split())
                if x.get("cells"):
                    cells = "".join(f"<td>{_tag(label) if c == 0 else ''}{_rich(t)}</td>" for c, t in enumerate(x["cells"]))
                    rows.append(f'<tr class="s" {attrs}>{cells}<td class="nc"><button class="n" aria-expanded="false" title="{e(tip)}">{n}</button></td></tr><tr class="sr" hidden><td colspan="{len(x["cells"]) + 1}"{defer(_quotes(S, cs, v))}></td></tr>')
                    continue
                if x.get("draw"):
                    art = (d / x["draw"]).read_bytes() if (d / x["draw"]).exists() and not x.get("draw_error") else b""
                    put(close_flow()) if flow else None
                    drawn_tip = "The sources have no such figure. It shows what the cited code and documents say." if S.code else "The sources have no such figure. It shows what the cited sentences say."
                    put(f'<figure class="drawn" data-u="{" ".join(x["cites"])}"><button class="zoom" title="Enlarge"><img src="data:image/svg+xml;base64,{base64.b64encode(art).decode()}" alt="{e(x["text"])}"></button><figcaption><details class="s" {attrs}{defer(_quotes(S, cs, v))}><summary><b>{_rich(x["rich"])}</b> <span class="tag" title="{drawn_tip}">Drawn for this brief</span>&nbsp;<span class="n" title="{e(tip)}">{n}</span></summary></details></figcaption></figure>')
                    continue
                more = ""
                if x["kind"] == "pointer" and docs:
                    more = " " + " ".join(f'<a class="go" href="{e(S.url(k))}">{e(docs[k]["name"])}</a>' for k in froms if k in docs and S.url(k))
                said = codepage.step(x, _rich) if S.code and x.get("step") else _rich(x.get("rich", x["text"]))
                if x.get("numbered"):
                    numbered.add(len(flow))
                flow.append((f'<details class="s" {attrs}{defer(_quotes(S, cs, v))}><summary>\x00TAG\x00{said}&nbsp;<span class="n" title="{e(tip)}">{n}</span></summary></details>{more and f"<p class=gos>{more}</p>"}', label, bool(x.get("bullet"))))
            if rows:
                heads = group[0]["heads"] + [""] * (len(group[0]["cells"]) - len(group[0]["heads"]))
                put(f'<div class="tw"><table{' class="ch"' if [h.strip().lower() for h in heads[-2:]] == ["start at", "then"] else ""}><thead><tr>{"".join(f"<th>{_rich(h)}</th>" for h in heads)}<th class="nc"><span class="vh">Quotes</span></th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>')
        elif b["kind"] == "figure" and S.figs.get(b["fig"], {}).get("view"):
            f, m = S.figs[b["fig"]], lfig.get(b["fig"], {})
            # A figure in the brief carries the units that it shows, and so their sentences.
            used.update(a["s"] for c in m.get("links", []) if c in units for a in units[c].get("anchors", []) if a.get("s"))
            cited.update(m.get("links", []))
            page = S.url(f.get("doc", ""))
            native = (f.get("native") or {}).get("url") or ""
            at = re.fullmatch(r"page (\d+)", f.get("src") or "")
            page = f"{page.split('#')[0]}#page={at[1]}" if page and at else page
            link = native if native.startswith("http") else page
            origin = f' <a href="{e(link)}">{"original file" if link == native else "in " + e(docs[f["doc"]]["name"]) if docs else "original page"}</a>' if link else ""
            put(f'<figure id="{e(b["fig"])}" data-u="{" ".join(m.get("links", []))}"><button class="zoom" title="Enlarge"><img src="{_img(d, f, embed)}" alt="{e(b["text"])}"></button><figcaption><b>{e(b["text"])}</b>{origin}</figcaption></figure>')
        elif b["kind"] == "code" and S.code and not S.code.data.get("snippets", True):
            put(_quotes(S, [units[c] for c in b["cites"] if c in units], None))
        elif b["kind"] == "code":
            used.update(a["s"] for c in b["cites"] if c in units for a in units[c].get("anchors", []) if a.get("s"))
            put(f'<div class="cb"><pre data-u="{" ".join(b["cites"])}"><code>{e(b["text"])}</code></pre><button class="copy">Copy</button></div>')
        elif b["kind"] == "recall":
            q, _, a = b.get("rich", b["text"]).partition("=>")
            put(f'<details class="q"><summary>{_rich(q.strip())}</summary><p>{_rich(a.strip())}</p></details>')
        i += 1
    if flow:
        put(close_flow())

    # ---- the map and the list of what was left out
    why = {s: w["reason"] for w in L.get("writeoffs", []) for s in expand(w["ids"])}

    def reason(sid: str) -> str:
        kind, _, note = why.get(sid, "").partition(":")
        note = note.strip()
        name = CUT_NAMES.get(kind, kind)
        if not kind and L.get("quick"):
            return f"Not used: {S.all[sid].get('under') or 'start'}"
        if not kind:
            return "Kept in the notes, not in the brief"
        return name if not note or note in units or note in number else f"{name}: {note}"

    data = []
    for k in [*docs] or [""]:
        mine = [s for s in S.prose if s.get("doc", "") == k]
        if mine:
            data.append({"k": k, "name": docs[k]["name"] if docs else "", "s": [[s["id"], "(a block of code)" if S.hide and s["kind"] == "code" else s["text"], "" if s["id"] in used else reason(s["id"])] for s in mine]})

    def strip(x: dict) -> str:
        n, stops, i = len(x["s"]), [], 0
        while i < n:
            j = i
            while j < n and (x["s"][j][2] == "") == (x["s"][i][2] == ""):
                j += 1
            stops.append(f"var(--{'keep' if x['s'][i][2] == '' else 'off'}) {100 * i / n:.2f}% {100 * j / n:.2f}%")
            i = j
        label = f"Sentences of {x['name'] or 'the original'}. Use the arrow keys to read them."
        return f'<div class="strip" tabindex="0" role="slider" aria-label="{e(label)}" aria-valuemin="1" aria-valuemax="{n}" aria-valuenow="1" data-k="{x["k"]}" style="background-image:linear-gradient(to right,{",".join(stops)})"></div>'

    kept = sum(not s[2] for x in data for s in x["s"])
    total = sum(len(x["s"]) for x in data)

    def row(x: dict, longest: int) -> str:
        u = S.url(x["k"])
        name = f'<a href="{e(u)}" title="{e(x["name"])}">{e(x["name"])}</a>' if u else f'<span title="{e(x["name"])}">{e(x["name"])}</span>'
        return f'<span class="dn">{name}</span><div style="width:{max(6, 100 * len(x["s"]) / longest):.1f}%">{strip(x)}</div>'

    by_group: dict[str, list[dict]] = {}
    for x in data:
        by_group.setdefault(docs[x["k"]].get("group", "") if docs else "", []).append(x)
    longest = max((len(x["s"]) for x in data), default=1)
    if not data:
        strips = ""
    elif not docs:
        strips = strip(data[0])
    elif len(by_group) > 1:
        strips = ""
        for g, xs in by_group.items():
            on, n = sum(not s[2] for x in xs for s in x["s"]), sum(len(x["s"]) for x in xs)
            lone = max(len(x["s"]) for x in xs)
            strips += f'<details class="grp"><summary><b>{e(g or "Other")}</b> <span>{len(xs)} document{"s" * (len(xs) != 1)}, {on:,} of {n:,} sentences used</span><i style="--p:{100 * on / n:.1f}%"></i></summary><div class="rows">{"".join(row(x, lone) for x in xs)}</div></details>'
    else:
        strips = f'<div class="rows">{"".join(row(x, longest) for x in data)}</div>'

    counts: dict[str, int] = {}
    for x in data:
        for s in x["s"]:
            if s[2]:
                k = s[2].split(":")[0]
                counts[k] = counts.get(k, 0) + 1
    order = sorted(counts.items(), key=lambda x: -x[1])
    if docs:
        cut = "" if L.get("quick") else f'<p class="sum">{_and([f"{n:,} {CUT_NOUNS.get(k, (k, k))[n != 1]}" for k, n in order])}.</p>' if order else ""
        group = None
        for x in data:
            g = docs[x["k"]].get("group", "")
            left_n = sum(bool(s[2]) for s in x["s"])
            if len(by_group) > 1 and g != group:
                group = g
                cut += f'<p class="gh">{e(g or "Other")}</p>'
            if left_n:
                cut += f'<details class="lo" data-k="{x["k"]}"><summary>{e(x["name"])} <span>{left_n:,} of {len(x["s"]):,}</span></summary></details>'
    else:
        cut = f'<details class="lo" data-k=""><summary>Sentences that this brief does not use <span>{sum(counts.values()):,} of {total:,}</span></summary></details>' if L.get("quick") else "".join(f'<details class="lo" data-k="" data-kind="{e(k)}"><summary>{e(k)} <span>{n:,}</span></summary></details>' for k, n in order)
    hidden = [f for f in L.get("figures", []) if f.get("use") != "inline"]
    left = [u for u in L["units"] if u["id"] not in cited]
    if docs and (hidden or left) and len(by_group) > 1:
        cut += '<p class="gh">Also</p>'
    if hidden:
        cut += f"<details><summary>Figures not shown <span>{len(hidden)}</span></summary>" + "".join(f"<p>{f['id'] + ' ' if not f.get('reason') else ''}{e(docs[S.figs[f['id']]['doc']]['name']) + ': ' if docs and f['id'] in S.figs else ''}{S.note(f.get('reason', ''))}</p>" for f in hidden) + "</details>"
    if left:
        rows_, last = [], None
        for u in left:
            home_ = next((S.doc(a) for a in u.get("anchors", []) if S.doc(a)), "")
            if docs and home_ != last:
                last = home_
                rows_.append(f'<p class="note">{e(docs[home_]["name"]) if home_ in docs else "Other"}</p>')
            rows_.append(f"<p>{e(u['text'])}</p>")
        cut += f'<details><summary>Noted, but not in the brief <span>{len(left):,}</span></summary>{"".join(rows_)}</details>'
    # A conflict that the brief already shows is not listed again.
    notes = [f"<p>{S.note(c['note'])}</p>" for c in L.get("conflicts", []) if c.get("unit") not in cited]
    home = next((x for x in sections if re.search(r"conflict|disagree|contradict|inconsisten", x["title"], re.IGNORECASE)), None)
    if home and notes:
        home["html"].append(f'<div class="cut"><details><summary>Also inconsistent <span>{len(notes)}</span></summary>{"".join(notes)}</details></div>')
        notes = []
    conf = "".join(notes)

    n, w = brief_words(brief), src["meta"]["words"]
    title = L.get("title") or src["meta"].get("title") or "Brief"
    judged = [given[x["key"]]["verdict"] for x in items if x["key"] in given]
    good = sum(v in ("SUPPORTED", "NEIGHBOR") for v in judged)
    trust = f"An independent reader confirmed {good:,} of {len(items):,} statements." if judged else "The quotes are exact. No second reader judged the statements."
    if S.code and not judged:
        trust = "No second reader verdicts are attached to these statements."
    if seen and S.code:
        disputed = sum(x["verdict"] != "right" for x in seen.values())
        trust = f"A code reader checked {len(seen):,} of {len(items):,} current statements and flagged {disputed:,}." + (f" {trust}" if judged else "")
    if S.code and (stale := len(set(looked(d)) - {x["key"] for x in items})):
        trust += f" Earlier reviews of {stale:,} statements no longer apply."
    days = sorted(x["updated"] for x in docs.values() if x.get("updated")) or ([src["meta"]["updated"]] if src["meta"].get("updated") else [])
    fresh = f"Captured {_day(src['meta']['captured'])}." if src["meta"].get("captured") else ""
    if days:
        fresh += f" {'Pages' if docs else 'Page'} last changed {_day(days[0]) if days[0] == days[-1] else 'between ' + _day(days[0]) + ' and ' + _day(days[-1])}."
    if docs:
        head = f"{len(docs)} documents, {w:,} words"
    else:
        url = S.url("")
        head = f'<a href="{e(url)}">{e(url.split("//")[-1].rstrip("/"))}</a>, {w:,} words' if url else f"{e(Path(src['meta'].get('path', '')).name)}, {w:,} words"
    ratio = n / max(1, w)
    meta = f"<p>{head}. Here: {n:,} words ({ratio:.0%}). About {minutes(w)} of reading becomes {minutes(n)}.</p><p>{trust} {fresh}</p>"
    if S.code:
        meta = codepage.head(S.code, brief, n, minutes(n), len(docs), trust.removeprefix("The quotes are exact. "), fresh)

    figure_map = f"""<section class="map" id="sources"><div class="mh"><b>{"The documents" if S.code else "The originals" if docs else "The original"}, sentence by sentence</b><span class="key"><i class="k"></i>used here ({kept:,})</span><span class="key"><i></i>left out ({total - kept:,})</span></div>
{strips}
<p class="readout" aria-live="polite">Select a sentence of the brief to see its quotes. The number after it counts them. Select a mark here to read the original.</p></section>""" if data else ""

    body = []
    for x in sections:
        low = x["title"].lower()
        if low.startswith("background"):
            body.append(f'<section id="{x["id"]}"><details class="bg"><summary><h2>{e(x["title"])} (optional)</h2></summary>{"".join(x["html"])}</details></section>')
        else:
            cls = ' class="answer"' if low in ("overview", "answer", "bottom line") else ""
            h = f"<h2>{e(x['title'])}</h2>" if x["title"] else ""
            body.append(f'<section id="{x["id"]}"{cls}>{h}{"".join(x["html"])}</section>')
    # The overview comes first. The map of the originals follows it.
    at = 1 if sections and sections[0]["title"].lower() in ("overview", "answer", "bottom line") else 0
    code_left = ""
    if S.code:
        o = codepage.outline_of(d)
        at = next((i for i, x in enumerate(sections) if x["title"].lower() == "the parts"), at)
        intro = [x for x in sections if x["title"].lower() in ("overview", "answer", "how it works")]
        if len(intro) == 2:
            duration = max(1, round(sum(x["words"] for x in intro) / WPM))
            links = [f'<a href="#{intro[0]["id"]}">Overview ({duration} min)</a>']
            for x in sections:
                if label := {"what happens when": "Trace a flow", "to change it": "Find a change"}.get(x["title"].lower()):
                    links.append(f'<a href="#{x["id"]}">{label}</a>')
            meta += f'<nav class="routes" aria-label="Reading options">{"".join(links)}</nav>'
        body.insert(at, codepage.picture(S.code, o, brief, codepage.slugs(sections, [x["name"] for x in o["parts"]]), defer=defer))
        docs_read = ""
        if docs:
            doc_rows = "".join(f'<p><a href="{e(u)}">{e(info["name"])}</a></p>' if (u := S.url(k)) else f'<p>{e(info["name"])}</p>' for k, info in docs.items())
            docs_read = f'<details{defer(doc_rows)}><summary>Documents read <span>{len(docs)}</span></summary></details>'
        code_left = f'<div class="cut code">{codepage.coverage(S.code, o, brief, defer=defer)}{docs_read}</div>'
    else:
        body.insert(at, figure_map)
    toc = ""
    named = [x for x in sections if x["title"]]
    if len(named) >= 4 and n >= 500:
        rows = "".join(f'<li><a href="#{x["id"]}">{e(x["title"])}</a>' + (f' <span>{minutes(x["words"])}</span>' if x["words"] >= WPM else "") + (f"<ol>{''.join(f'<li><a href=#{k}>{e(t)}</a></li>' for k, t in x['topics'])}</ol>" if len(x["topics"]) > 1 else "") + "</li>" for x in named)
        rows += ('<li><a href="#disagree">Disagreements</a></li>' if conf else "") + '<li><a href="#left-out">' + ("What was not read" if S.code else "What was left out") + '</a></li>'
        toc = f'<nav class="toc" aria-label="Contents"><button type="button" class="toc-hide" aria-expanded="true" aria-label="Hide table of contents" title="Hide contents">‹</button><details><summary>Contents</summary><ol>{rows}</ol></details></nav><button type="button" class="toc-show" aria-expanded="false" aria-label="Show table of contents" title="Show contents" hidden>Contents ›</button>'
    said = "documents" if docs else "source"
    heading = f"Where the {said} disagree" if docs else "Where the source disagrees with itself"
    page_data = [] if S.code else data
    left_cut = "" if S.code else f'<div class="cut">{cut or "<p>Nothing.</p>"}</div>'
    proof_json = json.dumps(proofs, ensure_ascii=False).replace("</", "<" + chr(92) + "/").replace("<!--", "<" + chr(92) + "u0021--")
    doc = f"""<!doctype html><html lang="{e(src['meta'].get('lang') or 'en')}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)} | skimproof brief</title><style>{_asset('brief.css')}</style>{toc}<main>
<h1>{e(title)}</h1><div class="meta">{meta}</div>
{''.join(body)}
{f'<section id="disagree"><h2>{heading}</h2><div class="cut">{conf}</div></section>' if conf else ''}
<section id="left-out"><h2>{"What was read, and what was not" if S.code else "What was left out"}</h2>{code_left}{left_cut}</section>
<footer>Made with <a href="https://bvolpato.github.io/skimproof/">skimproof</a>. Each statement rests on {"lines of code or sentences" if S.code else "quotes from the original"}.</footer></main><dialog id="zoom"><form method="dialog"><button>Close</button></form><div><img alt=""></div></dialog>
<script type="application/json" id="data">{json.dumps(page_data, ensure_ascii=False).replace("</", "<" + chr(92) + "/").replace("<!--", "<" + chr(92) + "u0021--")}</script><script type="application/json" id="proofs">{proof_json}</script><script>{_asset('brief.js')}</script></html>"""
    out = out or d / "brief.html"
    out.write_text(doc, encoding="utf-8")
    return out
