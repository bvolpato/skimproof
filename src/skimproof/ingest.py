"""Capture a URL, HTML, Markdown, or PDF file into a bundle."""

from __future__ import annotations

import datetime as dt
import io
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from importlib import resources
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlparse

from . import figures as F
from . import links, ocr
from .bundle import SkimError, build, merge, save
from .layout import figure_band, pdf_blocks, pdf_lines, unwrap
from .text import FIGURE_URL, Block, front_matter, parse_markdown, split_documents

SEEK = (0.5, 0.75, 0.9, 0.97)


def _asset(*parts: str) -> str:
    return resources.files("skimproof").joinpath(*parts).read_text(encoding="utf-8")


class _Shared:
    """One browser for all documents of a run. It starts only when a document needs it."""

    def __init__(self) -> None:
        self.pw = self.b = None

    def get(self):
        if self.b is None:
            from playwright.sync_api import sync_playwright

            self.pw = sync_playwright().start()
            try:
                self.b = self._launch()
            except Exception as e:
                self.close()
                raise SkimError(f"The headless browser did not start: {str(e).strip()[:600]}") from e
        return self.b

    def _launch(self):
        try:
            return self.pw.chromium.launch(headless=True)
        except Exception as e:
            if "Executable doesn't exist" not in str(e):
                raise
        print("First run: downloading a headless Chromium, one time.", file=sys.stderr)
        subprocess.run([sys.executable, "-m", "playwright", "install", "chromium-headless-shell"], check=True, stdout=subprocess.DEVNULL)
        return self.pw.chromium.launch(headless=True)

    def close(self) -> None:
        if self.b is not None:
            self.b.close()
        if self.pw is not None:
            self.pw.stop()
        self.b = self.pw = None


_run = _Shared()
_one_at_a_time = threading.Lock()  # the PDF library and the browser are not safe to share between threads


@contextmanager
def browser():
    yield _run.get()


READABLE = (".html", ".htm", ".md", ".markdown", ".txt", ".pdf")


def _sources(targets: list[str], out: Path) -> list[tuple[str, str]]:
    """Each input as (target, group). A folder gives all its documents, and each folder in it is a group. "-" reads standard input."""
    found: list[tuple[str, str]] = []

    def add(target: str, group: str) -> None:
        p = Path(target).expanduser()
        if target != "-" and not (p.suffix.lower() in (".md", ".markdown", ".txt") and p.is_file()):
            found.append((target, group))
            return
        docs = split_documents(sys.stdin.read() if target == "-" else _text(p))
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
        # An earlier bundle is not a source, also if it is in the folder that has the sources.
        files = sorted(x for x in p.rglob("*") if x.suffix.lower() in READABLE and x.is_file() and not any(y.startswith(".") for y in x.relative_to(p).parts) and not any(is_bundle(y) for y in x.parents if y.is_relative_to(p)))
        if not files:
            raise SkimError(f"No documents in {t}. Looked for {', '.join(READABLE)}.")
        for x in files:
            add(str(x), x.relative_to(p).parts[0].replace("-", " ") if len(x.relative_to(p).parts) > 1 else "")
    if not found:
        raise SkimError("There is nothing to capture: the input is empty.")
    return found


def is_bundle(d: Path) -> bool:
    return (d / "source.json").exists() and (d / "source.md").exists()


def is_code(targets: list[str]) -> bool:
    """One target that is a repository or a folder of code. Several targets are documents."""
    from . import repo

    if len(targets) != 1:
        return False
    return repo.is_repo_url(targets[0]) or (targets[0] != "-" and not re.match(r"https?://", targets[0]) and repo.has_code(Path(targets[0]).expanduser()))


def ingest(targets: str | list[str], out: Path, *, run_ocr: bool | str = True, storage_state: str | None = None, force: bool = False, docs_only: bool = False, snippets: bool = True) -> dict:
    """Capture one or more documents into one bundle. A failed capture leaves nothing behind and changes nothing."""
    targets = [targets] if isinstance(targets, str) else targets
    mode = "fast" if run_ocr is True else (run_ocr or "none")
    if out.exists() and not out.is_dir():
        raise SkimError(f"{out} is a file. Give another name with -o.")
    if storage_state and not Path(storage_state).is_file():
        raise SkimError(f"No such file: {storage_state}")
    full = out.exists() and any(out.iterdir())
    if full and not (force and is_bundle(out)):
        raise SkimError(f"{out} is not empty. Give another name with -o" + (", or replace that bundle with --force." if is_bundle(out) else "."))
    home = out.resolve()
    new = home
    with _one_at_a_time:
        try:
            if full:
                new = Path(tempfile.mkdtemp(prefix=f".{home.name}.", dir=home.parent))
            src = _ingest(targets, new, mode, storage_state) if docs_only or not is_code(targets) else _ingest_code(targets[0], new, mode, snippets)
            if full:
                _swap(home, new)
            return src
        except BaseException:
            if new.exists():
                shutil.rmtree(new, ignore_errors=True)
            raise


def _swap(home: Path, new: Path) -> None:
    """The old bundle can hold the work of an agent, and a new capture changes the numbers that it cites. So keep it, apart."""
    old = home.with_name(home.name + ".old")
    if old.exists():
        if not is_bundle(old):
            raise SkimError(f"{old} is in the way. Give another name with -o.")
        shutil.rmtree(old)
    new.chmod(home.stat().st_mode & 0o777)
    home.rename(old)
    new.rename(home)


def _ingest(targets: list[str], out: Path, mode: str, storage_state: str | None) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    found = _sources(targets, out)
    got: list[tuple[str, Path, dict]] = []
    failed: list[str] = []
    try:
        for n, (t, group) in enumerate(found, 1):
            home = out if len(found) == 1 else out / f"d{n}"
            home.mkdir(exist_ok=True)
            try:
                one = _one(t, home, storage_state, mode)
            except SkimError as e:
                failed.append(str(e))
                continue
            one["meta"]["group"] = one["meta"].get("group") or group
            got.append((t, home, one))
    finally:
        _run.close()
    if failed:  # a brief of only a part of the set would look complete
        raise SkimError("\n".join([*failed, f"{len(failed)} of {len(found)} documents failed, so nothing was saved."] if len(found) > 1 else failed))
    _read_images(got, mode)
    src = got[0][2] if len(got) == 1 else merge([(home.name, t, one) for t, home, one in got])
    if not any(s["kind"] != "heading" for s in src["sentences"]):
        unread = sum(one["meta"].get("unread_pages") or 0 for _, _, one in got)
        raise SkimError(f"There is no text to cite in {', '.join(targets)}." + (f" {unread} pages are images: install an OCR engine (skimproof[ocr]), or do not use --ocr none." if unread else ""))
    save(out, src)
    return src


def _ingest_code(target: str, out: Path, mode: str, snippets: bool) -> dict:
    """A repository: the code that can be cited, its map, and the documents that explain it. No code of it runs."""
    from . import codemap, repo, syntax
    from .bundle import SCHEMA

    out.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        folder = ""
        d = Path(target).expanduser()
        if repo.is_repo_url(target):
            tmp = Path(tempfile.mkdtemp(prefix="skimproof-"))
            d, folder = repo.clone(target, tmp / "clone")
        r = repo.inventory(d, folder)
        if not r.of("source"):
            raise SkimError(f"There is no source code in {target}. To read only its documents, add --docs.")
        take = codemap.save(out, r, syntax.index(r), snippets)
        images = repo.images(r, take)
        got: list[tuple[str, Path, dict]] = []
        for n, f in enumerate(take, 1):
            home = out / f"d{n}"
            home.mkdir()
            one = _from_markdown(f.text, home, base="", name=f.path, images=images)
            one["meta"] |= {"named": True, "title": f.path, "url": r.link(f.path), "path": f.path, "group": ""}
            got.append((f.path, home, one))
    finally:
        _run.close()
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
    _read_images(got, mode)
    src: dict = merge([(home.name, t, one) for t, home, one in got]) if got else {"meta": {"title": "", "url": "", "path": "", "lang": "en", "docs": [], "words": 0, "ocr": [], "schema": SCHEMA, "captured": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"), "extractor": "", "duplicate_blocks_dropped": 0}, "sentences": [], "figures": []}
    src["meta"] |= {"title": r.name, "kind": "repository", "url": r.base and re.sub(r"/(?:-/)?blob/.*$|/src/commit/.*$", "", r.base)}
    save(out, src)
    return src


def _read_images(got: list[tuple[str, Path, dict]], mode: str) -> None:
    """OCR after capture, several images at a time. Real SVG text is exact, so OCR is only for pixels and for text drawn as outlines."""
    engines = ocr.engines(mode)
    jobs = [(home / f["view"], f) for _, home, one in got for f in one["figures"] if engines and f.get("view") and len(f["layers"].get("svg") or []) < 3 and f["kind"] != "page render"]
    texts = ocr.read_all([path for path, _ in jobs], engines)
    for (_, f), text in zip(jobs, texts, strict=True):
        f["layers"]["ocr"] = text
        bad = ocr.disagreements(text)
        if bad:
            f["ocr_disagreement"] = bad
    for _, _, one in got:
        one["meta"]["ocr"] = engines
        links.annotate(one)


def _text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise SkimError(f"{path.name} is not UTF-8 text. Save it as UTF-8, and capture it again.") from None


def _one(target: str, out: Path, storage_state: str | None, mode: str) -> dict:
    path = Path(target).expanduser()
    if re.match(r"https?://", target) and (pdf := _remote_pdf(target, out)):
        src = _pdf(pdf, out, mode, url=target)
    elif re.match(r"https?://", target):
        md = None if storage_state else _remote_markdown(target)
        src = _from_markdown(md[0], out, base=md[1], name=unquote(urlparse(target).path).rsplit("/", 1)[-1], url=target) if md else _web(target, out, storage_state)
    elif not path.exists():
        raise SkimError(f"No such file: {target}")
    elif path.suffix.lower() in (".html", ".htm"):
        src = _web(path.resolve().as_uri(), out, None)
    elif path.suffix.lower() == ".pdf":
        src = _pdf(path, out, mode)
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
    return src


# ---------------------------------------------------------------- web


def _ascii(url: str) -> str:
    return quote(url, safe="%/:?#[]@!$&'()*+,;=~-._")


def _remote_markdown(url: str) -> tuple[str, str] | None:
    """The Markdown of a page that is a Markdown file. It is exact, and it needs no browser. None if there is none."""
    import urllib.error
    import urllib.request

    m = re.match(r"https?://github\.com/([^/]+/[^/]+)/blob/([^?#]+\.(?:md|markdown|rst|txt))(?:[?#].*)?$", url, re.IGNORECASE)
    raw = f"https://raw.githubusercontent.com/{m[1]}/{m[2]}" if m else url
    if not m and not re.search(r"\.(?:md|markdown)(?:[?#].*)?$", url, re.IGNORECASE):
        return None
    for wait in (0, 2, 5):
        time.sleep(wait)
        try:
            with urllib.request.urlopen(urllib.request.Request(_ascii(raw), headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
                if "html" in r.headers.get("Content-Type", ""):
                    return None
                return r.read().decode("utf-8", "replace"), raw.split("?")[0].split("#")[0]
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429:
                return None  # private or missing: the browser can have a better answer
        except (urllib.error.URLError, TimeoutError):
            pass
    return None


def _remote_pdf(url: str, out: Path) -> Path | None:
    """A browser downloads a PDF and does not show it, so get the file. None if the address is not a PDF."""
    import urllib.error
    import urllib.request

    if not re.search(r"\.pdf(?:[?#].*)?$|/pdf/", url, re.IGNORECASE):
        return None
    for wait in (0, 2, 5):
        time.sleep(wait)
        try:
            with urllib.request.urlopen(urllib.request.Request(_ascii(url), headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
                data = r.read()
            if data[:5] != b"%PDF-":
                return None
            f = out / "input" / (re.sub(r"[^\w.-]+", "-", unquote(urlparse(url).path).rsplit("/", 1)[-1]) or "document.pdf")
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(data)
            return f
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429:
                raise SkimError(f"{url}: HTTP {e.code}. Nothing was captured.") from None
        except (urllib.error.URLError, TimeoutError):
            pass
    raise SkimError(f"{url}: no answer. Nothing was captured. Try again later.")


def _open(page, url: str) -> None:
    """Open a page. An error page must never become a document."""
    status = 0
    for wait in (0, 3, 8):
        page.wait_for_timeout(wait * 1000)
        try:
            r = page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        except Exception as e:
            why = str(e).splitlines()[0]
            raise SkimError(f"{url}: {'it is a file to download, not a page. Download it and give the path' if 'Download is starting' in why else why}") from None
        status = r.status if r else 0
        if status < 400:
            return
        if status < 500 and status != 429:
            break
    hint = "Check the link. A private page can also answer this: use --storage-state." if status in (404, 410) else "For a page that needs a sign-in, use --storage-state." if status in (401, 403) else "Try again later."
    raise SkimError(f"{url}: HTTP {status}. Nothing was captured. {hint}")


def _web(url: str, out: Path, storage_state: str | None) -> dict:
    with browser() as b:
        ctx = b.new_context(
            viewport={"width": 1280, "height": 1000}, device_scale_factor=2, bypass_csp=True,
            storage_state=storage_state, reduced_motion="no-preference",
        )
        try:
            page = ctx.new_page()
            _open(page, url)
            try:
                page.wait_for_load_state("load" if url.startswith("file:") else "networkidle", timeout=8_000)
            except Exception:
                pass
            # Lazy images and charts render only near the viewport. A saved file has no lazy network content.
            if url.startswith("file:") and "<script" not in page.content():
                page.evaluate("Promise.all([...document.images].map((i) => { i.loading = 'eager'; return i.decode().catch(() => 0); }))")
            else:
                h = page.evaluate("document.documentElement.scrollHeight")
                for y in range(0, min(h, 120_000), 800):
                    page.evaluate(f"window.scrollTo(0,{y})")
                    page.wait_for_timeout(60)
                page.evaluate("window.scrollTo(0,0)")
                page.wait_for_timeout(500)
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
    blocks = unwrap(parse_markdown(md))
    _attach_captions(blocks, figs)
    local = url.startswith("file:")
    meta = {
        "title": info["title"], "url": info["canonical"] if local else info["url"], "named": bool(info["canonical"]) if local else 0 < len(info["title"]) <= 60, "group": info["group"] if local else "", "updated": info["updated"], "path": Path(unquote(urlparse(url).path)).name if local else "", "lang": info["lang"], "kind": "web",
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
    return _from_markdown(_text(path), out, base=path.resolve().as_uri(), name=path.name)


def _from_markdown(raw: str, out: Path, *, base: str, name: str, url: str = "", images: dict[str, bytes] | None = None) -> dict:
    front, text = front_matter(raw)
    blocks = unwrap(parse_markdown(text))
    figs: list[dict] = []
    seen: dict[str, str] = {}
    if any(bl.figures for bl in blocks):  # plain text needs no browser
        with browser() as b, b.new_context() as ctx:
            page = ctx.new_page()
            for bl in blocks:
                refs = []
                for ref in bl.figures:
                    src, _, alt = ref.partition("\x00")
                    if src not in seen:
                        fid = f"f{len(figs) + 1:02d}"
                        seen[src] = fid
                        f = {"id": fid, "tag": "img", "kind": "image", "src": src, "layers": {"alt": alt, "caption": "", "label": "", "title": ""}}
                        if images is not None:
                            from .repo import image_path

                            data, mime = images.get(image_path(name, src)), ""
                        else:
                            where = src if re.match(r"(https?:|data:)", src) else urljoin(base, src)
                            data, mime = _fetch(ctx, page, where)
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
                            f.setdefault("flags", []).append("image unavailable in the captured repository" if images is not None else "file not found")
                        figs.append(f)
                    refs.append(FIGURE_URL + seen[src] + "\x00" + alt)
                bl.figures = refs
    title = front.get("title") or next((b.text for b in blocks if b.kind == "heading"), name.rsplit(".", 1)[0])
    url = url or next((front[k] for k in ("url", "source", "link") if re.match(r"https?://", front.get(k, ""))), "")
    updated = next((front[k][:10] for k in ("updated", "modified", "last_modified", "last-modified", "date") if re.match(r"\d{4}-\d\d-\d\d", front.get(k, ""))), "")
    group = next((front[k] for k in ("group", "category") if front.get(k)), "")
    return build({"title": title, "path": "" if url else name, "url": url, "named": bool(front.get("title")), "group": group, "updated": updated, "kind": "markdown", "extractor": "markdown-it"}, blocks, figs)


_CAPTION = re.compile(r"^\s*((?:Figure|Fig\.|Table)\s*\d+[.:].{5,})", re.IGNORECASE | re.MULTILINE)


def _trim(im):
    """Without the empty margins of the page."""
    from PIL import ImageChops, ImageOps

    gray = im.convert("L")
    box = ImageChops.invert(gray).getbbox()
    return ImageOps.expand(im.crop(box), 24, "white") if box else im


def _read_scans(doc, texts: list[str], scans: list[int], out: Path, mode: str) -> tuple[list[str], int]:
    """Pages that are images have no text, so OCR them. Returns the texts and how many pages stay unread."""
    engines = ocr.engines("fast" if mode == "both" else mode)
    if not scans or not engines:
        return texts, len(scans)
    home = out / "input" / "pages"
    home.mkdir(parents=True, exist_ok=True)
    files = []
    for n in scans:
        f = home / f"{n + 1:04d}.png"
        doc[n].render(scale=2.4).to_pil().convert("L").save(f, compress_level=3)
        files.append(f)
    got = ocr.read_all(files, engines)
    texts = list(texts)
    for n, layers in zip(scans, got, strict=True):
        lines = next(iter(layers.values()), [])
        texts[n] = ocr.page_text(lines) or texts[n]
    return texts, sum(not texts[n].strip() for n in scans)


def _pdf(path: Path, out: Path, mode: str, url: str = "") -> dict:
    """Text by page. Figures are embedded images, plus a page render for each page with a numbered caption."""
    import pypdfium2 as pdfium
    from pypdfium2 import raw

    try:
        doc = pdfium.PdfDocument(str(path))
    except pdfium.PdfiumError as e:
        raise SkimError(f"{path.name} is not a PDF that can be read: {e}") from None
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

    texts = []
    for n in range(len(doc)):
        tp = doc[n].get_textpage()
        texts.append(pdf_lines(tp, doc[n].get_width()) or tp.get_text_bounded().replace("\r\n", "\n"))
    scans = [n for n, t in enumerate(texts) if len(t.split()) < 12 and any(doc[n].get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE]))]
    texts, unread = _read_scans(doc, texts, scans, out, mode)
    blocks = pdf_blocks(texts)
    if not any(b.kind == "heading" for b in blocks):  # a page number is better than no place at all
        at, placed = 0, []
        for b in blocks:
            if b.page and b.page != at:
                at = b.page
                placed.append(Block("heading", f"Page {at}", 2, page=at))
            placed.append(b)
        blocks = placed
    for n in range(len(doc)):
        page = doc[n]
        caps = [re.sub(r"\s+", " ", m[1]).strip() for m in _CAPTION.finditer(texts[n])]
        refs = []
        for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE]):
            try:
                im = obj.get_bitmap(render=True).to_pil()
            except Exception:
                continue
            if im.width >= 200 and im.height >= 120 and n not in scans:  # the image of a scanned page is its text
                refs.append(add(im, "", "embedded image", n + 1))
        if caps:
            band = figure_band(page.get_textpage(), caps[0], page.get_height()) if len(caps) == 1 and caps[0].lower().startswith("fig") else None
            im = page.render(scale=2.6, crop=(0, max(0, band[1]), 0, max(0, page.get_height() - band[0]))) if band else page.render(scale=2.2)
            refs.append(add(_trim(im.to_pil()), " | ".join(caps)[:600], "page render", n + 1))
        if refs:
            last = max((i for i, b in enumerate(blocks) if 0 < b.page <= n + 1), default=-1)
            blocks.insert(last + 1, Block("figure", "", figures=refs, page=n + 1))
    first = next((b.text for b in blocks if b.kind == "heading" and b.level == 1), "")
    title = (doc.get_metadata_dict().get("Title") or first or path.stem).strip()
    return build({"title": title, "path": "" if url else path.name, "url": url, "named": bool(url and title != path.stem), "kind": "pdf", "extractor": "pypdfium2" + (f", OCR for {len(scans) - unread} of {len(doc)} pages" if scans else ""), "pages": len(doc), "unread_pages": unread}, blocks, figs)
