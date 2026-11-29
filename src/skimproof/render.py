"""One self-contained reading page."""

from __future__ import annotations

import base64
import html
import io
import json
import re
from importlib import resources
from pathlib import Path
from urllib.parse import quote

from .bundle import load
from .checks import PROSE, brief_words, expand, parse_brief

WPM = 238  # mean silent reading rate for adult English non-fiction, Brysbaert 2019


def _asset(name: str) -> str:
    return resources.files("skimproof").joinpath("assets", name).read_text(encoding="utf-8")


def _img(d: Path, rel: str, embed: bool) -> str:
    if not embed:
        return rel
    from PIL import Image

    im = Image.open(d / rel)
    if im.width > 1500:
        im = im.resize((1500, round(im.height * 1500 / im.width)), Image.LANCZOS)
    png, jpg = io.BytesIO(), io.BytesIO()
    im.convert("RGB").save(png, "PNG", optimize=True)
    im.convert("RGB").save(jpg, "JPEG", quality=86, optimize=True)
    data, mime = (png, "png") if png.tell() <= jpg.tell() * 1.4 else (jpg, "jpeg")
    return f"data:image/{mime};base64," + base64.b64encode(data.getvalue()).decode()


def _minutes(words: int) -> str:
    m = words / WPM
    return f"{m:.0f} min" if m >= 3 else f"{m:.1f} min"


CUT_NAMES = {
    "detail": "Details", "restates": "Repeats something in the brief", "duplicate": "Repeats itself", "example": "Examples", "known": "Already known to the reader",
    "navigation": "Links and navigation", "boilerplate": "Boilerplate", "caption": "Captions", "transition": "Transitions",
}
TAGS = {
    "caveat": ("Keep in mind", "Something the source does not do, does not support, or has not tested, or a condition that it sets"),
    "conflict": ("Source contradicts itself", "Two places in the source do not agree"),
}
ACROSS = ("Documents disagree", "Two of the documents do not agree")


def _rich(text: str) -> str:
    """Escape, then allow bold and code. Nothing else from a brief becomes markup."""
    out = html.escape(text)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)


def render(d: Path, out: Path | None = None, embed: bool = True) -> Path:
    from .verify import _items

    src, L = load(d), json.loads((d / "ledger.json").read_text(encoding="utf-8"))
    brief = parse_brief((d / "brief.md").read_text(encoding="utf-8"))
    units = {u["id"]: u for u in L["units"]}
    figs = {f["id"]: f for f in src["figures"]}
    lfig = {f["id"]: f for f in L.get("figures", [])}
    url = src["meta"].get("url") or ""
    e = html.escape
    prose = [s for s in src["sentences"] if s["kind"] in PROSE]
    docs = {x["id"]: x for x in src["meta"].get("docs", [])}
    # A sentence number counts inside its own document.
    number: dict[str, int] = {}
    size: dict[str, int] = {}
    for s in prose:
        k = s.get("doc", "")
        size[k] = size.get(k, 0) + 1
        number[s["id"]] = size[k]
    doc_of = {s["id"]: s.get("doc", "") for s in src["sentences"]}
    verdicts: dict[int, dict] = {}
    if (d / "verify.json").exists():
        v = {x["key"]: x for x in json.loads((d / "verify.json").read_text(encoding="utf-8"))}
        verdicts = {x["line"]: v[x["key"]] for x in _items(brief, L, src) if x["key"] in v}

    def fragment(text: str) -> str:
        # A bare hyphen ends a prefix in a text fragment, so "--enable-pci" needs %2D.
        return quote(" ".join(text.split()[:8]), safe="").replace("-", "%2D")

    def source_of(a: dict) -> str:
        return doc_of.get(a["s"], "") if a.get("s") else (figs.get(a.get("fig", "")) or {}).get("doc", "")

    def where(a: dict) -> str:
        if a.get("s"):
            label = f"sentence {number[a['s']]}" if a["s"] in number else "the original"
            base = url
            if docs:
                x = docs[doc_of[a["s"]]]
                label, base = f"{e(x['name'])}, {label}", x["url"]
            if base.startswith("http"):
                return f'<a href="{e(base)}#:~:text={fragment(a["quote"])}">{label}</a>'
            return f"<span>{label}</span>"
        layer = {"svg": "drawn text", "caption": "caption", "alt": "alt text", "vision": "read from the image"}.get(a.get("layer", ""), "text in the image")
        return f"<span>figure, {layer}</span>"

    body, section, end = [], None, ""
    cited = {c for b in brief for c in b.get("cites", []) if b["kind"] != "recall"}
    used: set[str] = set()
    for b in brief:
        if b["kind"] == "heading":
            if section is not None:
                body.append(end)
            section = b["text"]
            closed = section.lower().startswith("background")
            end = "</details></section>" if closed else "</section>"
            if closed:
                body.append(f'<section><details class="bg"><summary><h2>{e(section)} (optional)</h2></summary>')
            else:
                body.append(f'<section class="{"answer" if section.lower() in ("answer", "bottom line") else ""}"><h2>{e(section)}</h2>')
        elif b["kind"] in ("sentence", "pointer"):
            cs = [units[c] for c in b["cites"] if c in units]
            ids = list(dict.fromkeys(a["s"] for u in cs for a in u.get("anchors", []) if a.get("s")))
            used.update(ids)
            kind = next((t for t in TAGS if any(u["type"] == t for u in cs)), "")
            name, tip = TAGS.get(kind, ("", ""))
            if kind == "conflict" and len({source_of(a) for u in cs if u["type"] == "conflict" for a in u.get("anchors", [])}) > 1:
                name, tip = ACROSS
            tag = f'<span class="tag" title="{tip}">{name}</span> ' if kind else ""
            rows = "".join(f"<p><q>{e(a.get('quote', ''))}</q> {where(a)}</p>" for u in cs for a in u.get("anchors", []))
            rows += "".join(f"<p>{e(u['derived']['expr'])} = {e(str(u['derived']['value']))}</p>" for u in cs if u.get("type") == "derived")
            v = verdicts.get(b["line"])
            if v:
                word = {"SUPPORTED": "supported", "NEIGHBOR": "supported by the sentences next to it", "SCOPE": "broader than the source", "UNSUPPORTED": "not supported"}.get(v["verdict"], v["verdict"].lower())
                rows += f'<p class="v">An independent reader: {word}.</p>'
            body.append(f'<details class="s" data-u="{" ".join(b["cites"])}" data-s="{" ".join(ids)}"><summary>{tag}{_rich(b.get("rich", b["text"]))}</summary><div class="src">{rows}</div></details>')
        elif b["kind"] == "figure" and figs.get(b["fig"], {}).get("view"):
            f, m = figs[b["fig"]], lfig.get(b["fig"], {})
            # A figure in the brief carries the units that it shows, and so their sentences.
            used.update(a["s"] for c in m.get("links", []) if c in units for a in units[c].get("anchors", []) if a.get("s"))
            cited.update(m.get("links", []))
            native = (f.get("native") or {}).get("url") or ""
            link = f' <a href="{e(native)}">original file</a>' if native.startswith("http") else ""
            body.append(f'<figure data-u="{" ".join(m.get("links", []))}"><img src="{_img(d, f["view"], embed)}" alt="{e(b["text"])}" loading="lazy"><figcaption><b>{e(b["text"])}</b>{link}</figcaption></figure>')
        elif b["kind"] == "code":
            used.update(a["s"] for c in b["cites"] if c in units for a in units[c].get("anchors", []) if a.get("s"))
            body.append(f'<pre data-u="{" ".join(b["cites"])}"><code>{e(b["text"])}</code></pre>')
        elif b["kind"] == "recall":
            q, _, a = b["text"].partition("=>")
            body.append(f'<details class="q"><summary>{e(q.strip())}</summary><p>{e(a.strip())}</p></details>')
    if section is not None:
        body.append(end)

    # The map: one mark for each sentence of the original, in order.
    why = {s: w["reason"] for w in L.get("writeoffs", []) for s in expand(w["ids"])}

    def reason(sid: str) -> str:
        kind, _, note = why.get(sid, "").partition(":")
        note = note.strip()
        name = CUT_NAMES.get(kind, kind).lower()
        if not kind:
            return "kept in the notes, not in the brief"
        return name if not note or note in units or note in number else f"{name}: {note}"

    def ticks(k: str) -> str:
        return "".join(f'<i class="{"k" if s["id"] in used else ""}" data-s="{s["id"]}"></i>' for s in prose if s.get("doc", "") == k)

    def one_strip(k: str, name: str) -> str:
        label = f"Sentences of {name}. Use the arrow keys to read them."
        return f'<div class="strip" tabindex="0" role="slider" aria-label="{e(label)}" aria-valuemin="1" aria-valuemax="{size[k]}" aria-valuenow="1" data-doc="{e(name)}" style="--n:{size[k]}">{ticks(k)}</div>'

    if docs:
        longest = max(size.values())
        strip = '<div class="rows">' + "".join(f'<span class="dn">{e(docs[k]["name"])}</span><div style="width:{max(12, 100 * size[k] / longest):.1f}%">{one_strip(k, docs[k]["name"])}</div>' for k in docs if k in size) + "</div>"
    else:
        strip = one_strip("", "the original")
    marks = {s["id"]: [number[s["id"]], (s["text"] if len(s["text"]) <= 260 else s["text"][:250].rsplit(" ", 1)[0] + "…"), "" if s["id"] in used else reason(s["id"])] for s in prose}

    groups: dict[str, list[tuple[str, str]]] = {}
    for w in L.get("writeoffs", []):
        kind, _, note = w["reason"].partition(":")
        for sid in expand(w["ids"]):
            if sid in number and sid not in used:
                groups.setdefault(kind, []).append((sid, "" if note.strip() in units or note.strip() in number else note.strip()))
    text = {s["id"]: s["text"] for s in prose}

    def lines(v: list[tuple[str, str]]) -> str:
        out, last = [], None
        for sid, note in v:
            if note and note != last:
                out.append(f'<p class="note">{e(note[0].upper() + note[1:])}</p>')
            last = note
            at = f"{e(docs[doc_of[sid]]['name'])} {number[sid]}" if docs else str(number[sid])
            out.append(f"<p><b>{at}</b> {e(text[sid])}</p>")
        return "".join(out)

    cut = "".join(f"<details><summary>{e(CUT_NAMES.get(k, k))} <span>{len(v)}</span></summary>{lines(v)}</details>" for k, v in sorted(groups.items(), key=lambda x: -len(x[1])))
    hidden = [f for f in L.get("figures", []) if f.get("use") != "inline"]
    if hidden:
        cut += f"<details><summary>Figures not shown <span>{len(hidden)}</span></summary>" + "".join(f"<p>{e(f.get('reason', ''))}</p>" for f in hidden) + "</details>"
    left = [u for u in L["units"] if u["id"] not in cited]
    if left:
        cut += f"<details><summary>Noted, but not in the brief <span>{len(left)}</span></summary>" + "".join(f"<p>{e(u['text'])}</p>" for u in left) + "</details>"
    conf = "".join(f"<p>{e(re.sub(r' ?' + chr(92) + '((?:s' + chr(92) + 'd+|f' + chr(92) + 'd+)' + chr(92) + ')', '', c['note']))}</p>" for c in L.get("conflicts", []))
    n, w = brief_words(brief), src["meta"]["words"]
    kept = sum(s["id"] in used for s in prose)
    title = L.get("title") or src["meta"].get("title") or "Brief"
    if docs:
        srcline = "".join(f'<li><a href="{e(x["url"])}">{e(x["name"])}</a> {x["words"]:,} words</li>' if x["url"].startswith("http") else f'<li>{e(x["name"])} {x["words"]:,} words</li>' for x in docs.values())
        srcline = f'<ul class="docs">{srcline}</ul>'
    else:
        srcline = f'<a href="{e(url)}">{e(url.split("//")[-1].rstrip("/"))}</a>' if url.startswith("http") else e(Path(src["meta"].get("path", "")).name)
    doc = f"""<!doctype html><html lang="{e(src['meta'].get('lang') or 'en')}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)} | skimproof brief</title><style>{_asset('brief.css')}</style><main>
<h1>{e(title)}</h1><div class="meta">{srcline}<p>{w:,} words to {n:,} ({n / max(1, w):.0%}). About {_minutes(w)} of text to {_minutes(n)}, at {WPM} words per minute.</p></div>
<div class="map"><div class="mh"><b>{"The originals" if docs else "The original"}, sentence by sentence</b><span class="key"><i class="k"></i>used here ({kept})</span><span class="key"><i></i>left out ({len(prose) - kept})</span></div>
{strip}
<p class="readout" aria-live="polite">Select a sentence in the brief to see where it comes from, or a mark above to read the original.</p></div>
{''.join(body)}
{f'<h2>Where the {"documents disagree" if docs else "source disagrees with itself"}</h2><div class="cut">{conf}</div>' if conf else ''}
<h2>What was left out</h2><div class="cut">{cut or '<p>Nothing.</p>'}</div>
<footer>Made with <a href="https://bvolpato.github.io/skimproof/">skimproof</a>. Each sentence rests on quotes from the original.</footer></main>
<script type="application/json" id="marks">{json.dumps(marks, ensure_ascii=False).replace("</", "<" + chr(92) + "/")}</script><script>{_asset('brief.js')}</script></html>"""
    out = out or d / "brief.html"
    out.write_text(doc, encoding="utf-8")
    return out
