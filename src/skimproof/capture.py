"""Capture a URL, HTML, Markdown, or PDF file into a bundle."""

from __future__ import annotations

import io
import re
import shutil
import sys
from contextlib import contextmanager
from importlib import resources
from pathlib import Path
from urllib.parse import unquote, urlparse

from . import figures as F
from . import links, ocr
from .bundle import build, merge, save
from .text import FIGURE_URL, Block, front_matter, parse_markdown, split_documents

SEEK = (0.5, 0.75, 0.9, 0.97)


def _asset(*parts: str) -> str:
    return resources.files("skimproof").joinpath(*parts).read_text(encoding="utf-8")


@contextmanager
def browser():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        try:
            yield b
        finally:
            b.close()


READABLE = (".html", ".htm", ".md", ".markdown", ".txt", ".pdf")


def _sources(targets: list[str], out: Path) -> list[tuple[str, str]]:
    """Each input as (target, group). A folder gives all its documents, and each folder in it is a group. "-" reads standard input."""
    found: list[tuple[str, str]] = []

    def add(target: str, group: str) -> None:
        p = Path(target).expanduser()
        if target != "-" and not (p.suffix.lower() in (".md", ".markdown", ".txt") and p.is_file()):
            found.append((target, group))
            return
        docs = split_documents(sys.stdin.read() if target == "-" else p.read_text(encoding="utf-8"))
        if target != "-" and len(docs) < 2:
            found.append((target, group))
            return
        (out / "input").mkdir(parents=True, exist_ok=True)
        for d in docs:
            f = out / "input" / f"{len(found) + 1:03d}-{'stdin' if target == '-' else p.stem}.md"
            f.write_text(d, encoding="utf-8")
            found.append((str(f), group))

    for t in targets:
        p = Path(t).expanduser()
        if t == "-" or re.match(r"https?://", t) or not p.is_dir():
            add(t, "")
            continue
        files = sorted(x for x in p.rglob("*") if x.suffix.lower() in READABLE and x.is_file() and not any(y.startswith(".") for y in x.relative_to(p).parts))
        if not files:
            raise SystemExit(f"No documents in {t}. Looked for {', '.join(READABLE)}.")
        for x in files:
            add(str(x), x.relative_to(p).parts[0].replace("-", " ") if len(x.relative_to(p).parts) > 1 else "")
    return found


def ingest(targets: str | list[str], out: Path, *, run_ocr: bool = True, storage_state: str | None = None, force: bool = False) -> dict:
    """Capture one or more documents into one bundle."""
    targets = [targets] if isinstance(targets, str) else targets
    if out.exists() and any(out.iterdir()):
        ours = {"source.json", "source.md", "figures", "input", "ledger.json", "ledger.d", "draft.md", "brief.md", "pairs.md", "verify.json", "verify.d", "brief.html", "blind.json", "blind.d"}
        # A folder such as d1 is ours only in a bundle.
        parts_of = [x for x in out.iterdir() if (out / "source.json").exists() and re.fullmatch(r"d\d+|pairs-\d+\.md", x.name)]
        if not force or {x.name for x in out.iterdir()} - ours - {x.name for x in parts_of}:
            raise SystemExit(f"{out} is not empty. Choose a new directory, or pass --force to replace a bundle.")
        for old in [out / "figures", out / "input", *(x for x in parts_of if x.is_dir())]:
            shutil.rmtree(old, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    found = _sources(targets, out)
    if len(found) == 1:
        src = _one(found[0][0], out, run_ocr, storage_state)
    else:
        parts = []
        for n, (t, group) in enumerate(found, 1):
            (out / f"d{n}").mkdir(exist_ok=True)
            one = _one(t, out / f"d{n}", run_ocr, storage_state)
            one["meta"]["group"] = one["meta"].get("group") or group
            parts.append((f"d{n}", t, one))
        src = merge(parts)
    save(out, src)
    return src


def _one(target: str, out: Path, run_ocr: bool, storage_state: str | None) -> dict:
    path = Path(target).expanduser()
    if re.match(r"https?://", target):
        src = _web(target, out, storage_state)
    elif not path.exists():
        raise SystemExit(f"No such file: {target}")
    elif path.suffix.lower() in (".html", ".htm"):
        src = _web(path.resolve().as_uri(), out, None)
    elif path.suffix.lower() == ".pdf":
        src = _pdf(path, out)
    else:
        src = _markdown(path, out)
    for f in src["figures"]:
        # Local paths can hold a user name. Keep the file name only.
        for holder, key in ((f, "src"), (f.get("native") or {}, "url")):
            if str(holder.get(key, "")).startswith("file:"):
                holder[key] = holder[key].rsplit("/", 1)[-1]
        hint = F.guess_decorative(f)
        if hint:
            f.setdefault("flags", []).append(f"maybe decorative: {hint}")
        # Real SVG text is exact. OCR is only for pixels and for SVG text drawn as outlines.
        if run_ocr and f.get("view") and len(f["layers"].get("svg") or []) < 3:
            f["layers"]["ocr"] = ocr.read(out / f["view"])
            bad = ocr.disagreements(f["layers"]["ocr"])
            if bad:
                f["ocr_disagreement"] = bad
    src["meta"]["ocr"] = ocr.available() if run_ocr else []
    links.annotate(src)
    return src


# ---------------------------------------------------------------- web


def _web(url: str, out: Path, storage_state: str | None) -> dict:
    with browser() as b:
        ctx = b.new_context(
            viewport={"width": 1280, "height": 1000}, device_scale_factor=2, bypass_csp=True,
            storage_state=storage_state, reduced_motion="no-preference",
        )
        try:
            page = ctx.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=60_000)
            try:
                page.wait_for_load_state("networkidle", timeout=8_000)
            except Exception:
                pass
            # Lazy images and charts render only near the viewport.
            h = page.evaluate("document.documentElement.scrollHeight")
            for y in range(0, min(h, 120_000), 700):
                page.evaluate(f"window.scrollTo(0,{y})")
                page.wait_for_timeout(100)
            page.evaluate("window.scrollTo(0,0)")
            page.wait_for_timeout(600)
            page.evaluate(_asset("page.js"))
            info = page.evaluate("__skimproof.tag()")
            page.evaluate("__skimproof.uncover()")
            figs = [_capture_figure(ctx, page, raw, out) for raw in info["figures"]]
            page.evaluate("__skimproof.swap()")
            page.add_script_tag(content=_asset("vendor", "copy-as-markdown.js") + "\nglobalThis.CopyAsMarkdown = CopyAsMarkdown;")
            got = page.evaluate("__skimproof.extract()")
        finally:
            ctx.close()
    md, used = _choose(got, [f["id"] for f in figs])
    blocks = parse_markdown(md)
    _attach_captions(blocks, figs)
    local = url.startswith("file:")
    meta = {
        "title": info["title"], "url": info["canonical"] if local else info["url"], "named": local and bool(info["canonical"]), "group": info["group"] if local else "", "updated": info["updated"], "path": Path(unquote(urlparse(url).path)).name if local else "", "lang": info["lang"], "kind": "web",
        "extractor": used, "skipped_visuals": info["skipped"],
    }
    return build(meta, blocks, figs)


def _prose(md: str) -> int:
    """Words that a brief can cite sentence by sentence. A page inside one code block has none."""
    return sum(len(b.text.split()) for b in parse_markdown(md) if b.kind in ("para", "item", "quote", "row"))


def _choose(got: dict, ids: list[str]) -> tuple[str, str]:
    """Use the site extractor only if it kept the prose and the figures that the page shows."""
    g, s = got["generic"], got["site"]
    if s:
        kept = sum(FIGURE_URL + i in s for i in ids)
        have = sum(FIGURE_URL + i in g for i in ids)
        if _prose(s) >= 0.6 * _prose(g) and kept >= have:
            return s, f"copy-as-markdown: {got['name']}"
    return g, "copy-as-markdown: generic" + (f" (site extractor {got['name']} lost prose or figures)" if got["name"] else "")


def _attach_captions(blocks: list[Block], figs: list[dict]) -> None:
    """A caption block that the figure already carries would count twice. Mark it as a caption."""
    caps = {re.sub(r"\W+", "", (f["layers"].get("caption") or "")).lower() for f in figs} - {""}
    for b in blocks:
        if b.kind == "para" and re.sub(r"\W+", "", b.text).lower() in caps:
            b.kind = "caption"


def _capture_figure(ctx, page, raw: dict, out: Path) -> dict:
    fid = raw["id"]
    f = {
        "id": fid, "tag": raw["tag"], "src": raw["src"], "rendered": [raw["width"], raw["height"]], "ariaHidden": raw["ariaHidden"],
        "layers": {"alt": raw["alt"], "label": raw["label"], "title": raw["title"], "caption": raw["caption"]},
    }
    f["kind"] = {"img": "image", "svg": "inline svg", "video": "video", "canvas": "canvas"}.get(raw["tag"], "embed")
    loc = page.locator(f"[data-skimproof='{fid}']")
    data, mime = (None, "")
    if raw["tag"] == "img" and raw["src"]:
        data, mime = _fetch(ctx, page, raw["src"])
    if data:
        f["native"] = F.store_native(out, fid, data, mime, "" if raw["src"].startswith("data:") else raw["src"])
        try:
            if f["native"]["mime"] == "image/svg+xml":
                f["kind"] = "svg"
                _svg_views(ctx, out, f, data)
            else:
                F.raster_views(out, f, data)
            return f
        except Exception as e:
            f.setdefault("flags", []).append(f"native file not decodable ({type(e).__name__}), view is a screenshot")
    if raw["tag"] == "svg" and raw["markup"]:
        f["native"] = F.store_native(out, fid, raw["markup"].encode(), "image/svg+xml")
    if raw["tag"] == "video":
        f["native"] = {"path": "", "mime": "video", "url": raw["src"]}
        f.setdefault("flags", []).append("video: file not downloaded")
        if raw["poster"]:
            pdata, pm = _fetch(ctx, page, raw["poster"])
            if pdata:
                F.store_native(out, fid, pdata, pm, raw["poster"])
    _element_views(page, loc, out, f)
    return f


def _fetch(ctx, page, url: str) -> tuple[bytes | None, str]:
    if url.startswith("data:"):
        import base64

        head, _, body = url.partition(",")
        raw = base64.b64decode(body) if ";base64" in head else unquote(body).encode()
        return raw, head[5:].split(";")[0]
    if url.startswith("file:"):
        p = Path(unquote(urlparse(url).path))
        return (p.read_bytes(), "") if p.exists() else (None, "")
    if not url.startswith("http"):
        return None, ""
    try:
        r = ctx.request.get(url, timeout=30_000, headers={"Referer": page.url})
        return (r.body(), r.headers.get("content-type", "")) if r.ok else (None, "")
    except Exception:
        return None, ""


def _svg_views(ctx, out: Path, f: dict, data: bytes) -> None:
    """Render an SVG file alone, without scripts or network, at several points of its animation."""
    iso = ctx.browser.new_context(viewport={"width": 1400, "height": 1000}, device_scale_factor=2, java_script_enabled=False)
    try:
        iso.route("**/*", lambda r: r.abort())
        pg = iso.new_page()
        body = re.sub(r"<\?xml[^>]*\?>|<!DOCTYPE[^>]*>", "", data.decode("utf-8", "replace"))
        pg.set_content(f"<body style='margin:0;background:#fff'>{body}</body>", wait_until="commit")
        pg.wait_for_timeout(250)
        pg.evaluate(_asset("page.js"))
        _sample(pg, pg.locator("svg").first, out, f)
    finally:
        iso.close()


def _element_views(page, loc, out: Path, f: dict) -> None:
    try:
        loc.scroll_into_view_if_needed(timeout=4_000)
        page.wait_for_timeout(500)
        wrap = None
        if f["tag"] in ("svg", "canvas") and loc.evaluate("e => __skimproof.withLegend(e)"):
            wrap = page.locator(f"[data-skimproof-frame='{f['id']}']")
            legend = wrap.evaluate("(w, id) => { const e = w.querySelector(`[data-skimproof='${id}']`); return w.innerText.replace(e.innerText || '', '').replace(/\\s+/g, ' ').trim(); }", f["id"])
            if legend:
                f["layers"]["near"] = legend[:400]
        _sample(page, loc, out, f, live=f["tag"] in ("svg", "canvas", "video"), shoot=wrap)
    except Exception as e:
        f.setdefault("flags", []).append(f"screenshot failed: {type(e).__name__}")


def _sample(page, loc, out: Path, f: dict, live: bool = False, shoot=None) -> None:
    """Choose the most complete frame. A frame in the middle of an animation can state false numbers."""
    from PIL import Image

    def shot() -> tuple[bytes, list[str], float]:
        png = (shoot or loc).screenshot(type="png", timeout=8_000)
        try:
            txt, weight = loc.evaluate("e => e.tagName.toLowerCase() === 'svg' ? [__skimproof.svgText(e), __skimproof.svgWeight(e)] : [[], 0]")
        except Exception:
            txt, weight = [], 0.0
        return png, txt, weight

    css = page.evaluate("__skimproof.animations()") > 0 or loc.evaluate("e => !!e.querySelector && !!e.querySelector('animate,set,animateTransform,animateMotion')")
    shots: list[tuple[bytes, list[str], float]] = []
    if css and not live:
        for frac in SEEK:
            page.evaluate("f => __skimproof.seek(f)", frac)
            page.wait_for_timeout(120)
            shots.append(shot())
        how = "animated: frames at 50, 75, 90, and 97% of the loop"
    elif live:
        for wait in (200, 2_500, 5_000):
            page.wait_for_timeout(wait)
            shots.append(shot())
        how = "script-driven: frames sampled over about 8 s"
    else:
        shots.append(shot())
        how = "static"
    uniq = [s for i, s in enumerate(shots) if i == 0 or s[0] != shots[i - 1][0]]
    if len(uniq) == 1:
        f["view"] = F.save_png(out, f["id"], "view", Image.open(io.BytesIO(uniq[0][0])))
        f["state"] = "static"
        f["layers"]["svg"] = uniq[0][1]
        return
    f["frames"] = [F.save_png(out, f["id"], f"frame-{i + 1}", Image.open(io.BytesIO(s[0]))) for i, s in enumerate(uniq)]
    # Most visible text wins, weighted by opacity. Within 2%, the later frame wins.
    top = max(u[2] for u in uniq)
    best = max(i for i, u in enumerate(uniq) if u[2] >= top * 0.98)
    f["view"] = f["frames"][best]
    f["layers"]["svg"] = uniq[best][1]
    f["state"] = f"{how}; view is frame {best + 1} of {len(uniq)}"
    f.setdefault("flags", []).append("animated: check that the view is the end state")


# ---------------------------------------------------------------- markdown and pdf


def _markdown(path: Path, out: Path) -> dict:
    front, text = front_matter(path.read_text(encoding="utf-8"))
    blocks = parse_markdown(text)
    figs: list[dict] = []
    seen: dict[str, str] = {}
    with browser() as b:
        ctx = b.new_context()
        page = ctx.new_page()
        for bl in blocks:
            refs = []
            for ref in bl.figures:
                src, _, alt = ref.partition("\x00")
                if src not in seen:
                    fid = f"f{len(figs) + 1:02d}"
                    seen[src] = fid
                    f = {"id": fid, "tag": "img", "kind": "image", "src": src, "layers": {"alt": alt, "caption": "", "label": "", "title": ""}}
                    url = src if re.match(r"(https?:|data:)", src) else (path.parent / unquote(src)).resolve().as_uri()
                    data, mime = _fetch(ctx, page, url)
                    if data:
                        f["native"] = F.store_native(out, fid, data, mime, src)
                        try:
                            if f["native"]["mime"] == "image/svg+xml":
                                f["kind"] = "svg"
                                _svg_views(ctx, out, f, data)
                            else:
                                F.raster_views(out, f, data)
                        except Exception as e:
                            f.setdefault("flags", []).append(f"not decodable: {type(e).__name__}")
                    else:
                        f.setdefault("flags", []).append("file not found")
                    figs.append(f)
                refs.append(FIGURE_URL + seen[src] + "\x00" + alt)
            bl.figures = refs
        ctx.close()
    title = front.get("title") or next((b.text for b in blocks if b.kind == "heading"), path.stem)
    url = next((front[k] for k in ("url", "source", "link") if re.match(r"https?://", front.get(k, ""))), "")
    updated = next((front[k][:10] for k in ("updated", "modified", "last_modified", "last-modified", "date") if re.match(r"\d{4}-\d\d-\d\d", front.get(k, ""))), "")
    group = next((front[k] for k in ("group", "category") if front.get(k)), "")
    return build({"title": title, "path": path.name, "url": url, "named": bool(front.get("title")), "group": group, "updated": updated, "kind": "markdown", "extractor": "markdown-it"}, blocks, figs)


_CAPTION = re.compile(r"^\s*((?:Figure|Fig\.|Table)\s*\d+[.:].{5,})", re.IGNORECASE | re.MULTILINE)


def _pdf(path: Path, out: Path) -> dict:
    """Text by page. Figures are embedded images, plus a page render for each page with a numbered caption."""
    import pypdfium2 as pdfium
    from pypdfium2 import raw

    doc = pdfium.PdfDocument(str(path))
    blocks: list[Block] = []
    figs: list[dict] = []

    def add(im, caption: str, kind: str, page_no: int) -> str:
        fid = f"f{len(figs) + 1:02d}"
        buf = io.BytesIO()
        im.convert("RGB").save(buf, "PNG")
        f = {"id": fid, "tag": "pdf", "kind": kind, "src": f"page {page_no}", "layers": {"alt": None, "caption": caption, "label": "", "title": ""}}
        f["native"] = F.store_native(out, fid, buf.getvalue(), "image/png")
        F.raster_views(out, f, buf.getvalue())
        figs.append(f)
        return FIGURE_URL + fid + "\x00" + caption

    for n in range(len(doc)):
        page = doc[n]
        text = page.get_textpage().get_text_bounded().replace("\r\n", "\n").replace("￾", "-")
        caps = [re.sub(r"\s+", " ", m[1]).strip() for m in _CAPTION.finditer(text)]
        blocks.append(Block("heading", f"Page {n + 1}", 2))
        text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
        for para in re.split(r"\n\s*\n|(?<=[.:?!])\n(?=[A-Z])", text):
            para = re.sub(r"\s+", " ", para).strip()
            if para:
                blocks.append(Block("para", para))
        refs = []
        for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE]):
            try:
                im = obj.get_bitmap(render=True).to_pil()
            except Exception:
                continue
            if im.width >= 200 and im.height >= 120:
                refs.append(add(im, "", "embedded image", n + 1))
        if caps:
            refs.append(add(page.render(scale=2.2).to_pil(), " | ".join(caps)[:600], "page render", n + 1))
        if refs:
            blocks.append(Block("figure", "", figures=refs))
    title = (doc.get_metadata_dict().get("Title") or path.stem).strip()
    return build({"title": title, "path": path.name, "url": "", "kind": "pdf", "extractor": "pypdfium2", "pages": len(doc)}, blocks, figs)
