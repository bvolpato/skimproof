"""One self-contained reading page."""

from __future__ import annotations

import base64
import html
import io
import json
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


def render(d: Path, out: Path | None = None, embed: bool = True) -> Path:
    src, L = load(d), json.loads((d / "ledger.json").read_text(encoding="utf-8"))
    brief = parse_brief((d / "brief.md").read_text(encoding="utf-8"))
    units = {u["id"]: u for u in L["units"]}
    sents = {s["id"]: s for s in src["sentences"]}
    figs = {f["id"]: f for f in src["figures"]}
    lfig = {f["id"]: f for f in L.get("figures", [])}
    url = src["meta"].get("url") or ""
    e = html.escape

    def where(a: dict) -> str:
        if a.get("s"):
            label = a["s"]
            if url.startswith("http"):
                frag = quote(" ".join(a["quote"].split()[:8]))
                return f'<a href="{e(url)}#:~:text={frag}">{label}</a>'
            return label
        return f"{a['fig']} {a.get('layer', '')}"

    body, section, end = [], None, ""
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
            ids = " ".join(dict.fromkeys(a["s"] for u in cs for a in u.get("anchors", []) if a.get("s")))
            limit = " limit" if any(u["type"] == "caveat" for u in cs) else ""
            rows = "".join(
                f"<p><q>{e(a.get('quote', ''))}</q> {where(a)}</p>" for u in cs for a in u.get("anchors", [])
            ) + "".join(f"<p>{e(u['derived']['expr'])} = {e(str(u['derived']['value']))}</p>" for u in cs if u.get("type") == "derived")
            body.append(f'<details class="s{limit}" data-u="{" ".join(b["cites"])}" data-s="{ids}"><summary>{e(b["text"])}</summary><div class="src">{rows}</div></details>')
        elif b["kind"] == "figure" and figs.get(b["fig"], {}).get("view"):
            f, m = figs[b["fig"]], lfig.get(b["fig"], {})
            native = (f.get("native") or {}).get("url") or ""
            link = f' <a href="{e(native)}">native file</a>' if native.startswith("http") else ""
            body.append(f'<figure data-u="{" ".join(m.get("links", []))}"><img src="{_img(d, f["view"], embed)}" alt="{e(b["text"])}" loading="lazy"><figcaption><b>{e(b["text"])}</b>{link}</figcaption></figure>')
        elif b["kind"] == "code":
            body.append(f'<pre data-u="{" ".join(b["cites"])}"><code>{e(b["text"])}</code></pre>')
        elif b["kind"] == "recall":
            q, _, a = b["text"].partition("=>")
            body.append(f'<details class="q"><summary>{e(q.strip())}</summary><p>{e(a.strip())}</p></details>')
    if section is not None:
        body.append(end)

    rank = {"must": 3, "should": 2, "could": 1}
    best: dict[str, str] = {}
    for u in L["units"]:
        for a in u.get("anchors", []):
            if a.get("s") and rank[u["tier"]] > rank.get(best.get(a["s"], ""), 0):
                best[a["s"]] = u["tier"]
    prose = [s for s in src["sentences"] if s["kind"] in PROSE]
    strip = "".join(f'<i class="{best.get(s["id"], "")}" data-s="{s["id"]}" title="{s["id"]}: {best.get(s["id"], "written off")}"></i>' for s in prose)

    groups: dict[str, list[str]] = {}
    for w in L.get("writeoffs", []):
        groups.setdefault(w["reason"].split(":")[0], []).extend(expand(w["ids"]))
    cut = "".join(
        f"<details><summary>{e(k)}: {len(v)} sentences</summary>" + "".join(f"<p>{s}: {e(sents[s]['text'][:220])}</p>" for s in v if s in sents) + "</details>"
        for k, v in sorted(groups.items(), key=lambda x: -len(x[1]))
    )
    folded = "".join(f"<p>{f['id']}, {e(f.get('use', ''))}: {e(f.get('reason', ''))}</p>" for f in L.get("figures", []) if f.get("use") != "inline")
    if folded:
        cut += f"<details><summary>figures not shown: {sum(f.get('use') != 'inline' for f in L['figures'])}</summary>{folded}</details>"
    left = [u for u in L["units"] if u["id"] not in {c for b in brief for c in b.get("cites", [])}]
    if left:
        cut += f"<details><summary>kept in the ledger, not in the brief: {len(left)} units</summary>" + "".join(f"<p>{e(u['text'])}</p>" for u in left) + "</details>"
    conf = "".join(f"<p>{e(c['note'])}</p>" for c in L.get("conflicts", []))
    n = brief_words(brief)
    w = src["meta"]["words"]
    title = L.get("title") or src["meta"].get("title") or "Brief"
    srcline = f'<a href="{e(url)}">{e(url.split("//")[-1].rstrip("/"))}</a>' if url.startswith("http") else e(Path(src["meta"].get("path", "")).name)
    doc = f"""<!doctype html><html lang="{e(src['meta'].get('lang') or 'en')}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)} | skimproof brief</title><style>{_asset('brief.css')}</style><main>
<h1>{e(title)}</h1><p class="meta">{srcline}. {w:,} words to {n:,} ({n / max(1, w):.0%}), about {_minutes(w)} to {_minutes(n)} of text at {WPM} words per minute. Select a sentence to see its source.</p>
<div class="strip" role="img" aria-label="Source map: one tick per source sentence, in order">{strip}</div>
<div class="legend"><span style="--c:var(--must)">must keep</span><span style="--c:var(--should)">should keep</span><span style="--c:var(--could)">on request</span><span style="--c:var(--off)">written off, listed below</span><span style="--c:var(--limit)">source of the selected sentence</span></div>
{''.join(body)}
{f'<h2>Where the source disagrees with itself</h2><div class="cut">{conf}</div>' if conf else ''}
<h2>What was cut</h2><div class="cut">{cut or '<p>Nothing.</p>'}</div>
<footer>Made with <a href="https://bvolpato.github.io/skimproof/">skimproof</a>. Amber bars mark limits.</footer></main><script>{_asset('brief.js')}</script></html>"""
    out = out or d / "brief.html"
    out.write_text(doc, encoding="utf-8")
    return out
