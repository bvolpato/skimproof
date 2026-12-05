#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "pillow>=11",
#     "playwright>=1.50",
# ]
# ///
"""Manage the skimproof public examples catalog (demos/catalog.json, demos/pages/, demos/catalog/).

Usage:
  uv run scripts/catalog.py add <bundle_dir> --slug <slug> --title <title> --category <cat> --tagline <text> [--url <url>] [--repo <owner/repo>] [--languages Rust,C] [--featured]
  uv run scripts/catalog.py preview <slug> [--all]
  uv run scripts/catalog.py validate
"""

from __future__ import annotations

import argparse
import html
import io
import json
import re
import shutil
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DEMOS = ROOT / "demos"
PAGES = DEMOS / "pages"
PREVIEWS = DEMOS / "catalog"
CATALOG = DEMOS / "catalog.json"

WPM = 238


def _minutes(words: int) -> str:
    m = words / WPM
    if m >= 90:
        return f"{m / 60:.1f} hours"
    return f"{m:.0f} min" if m >= 3 else f"{m:.1f} min"


def _load_catalog() -> list[dict]:
    if not CATALOG.exists():
        return []
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def _save_catalog(entries: list[dict]) -> None:
    CATALOG.parent.mkdir(parents=True, exist_ok=True)
    CATALOG.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _extract_html_stats(page: Path) -> dict:
    raw = page.read_text(encoding="utf-8", errors="replace")
    doc_m = re.search(r"Here:\s+(\d[\d,]*)\s+words\s*\([^)]*\)\.\s*About\s+[^.]+\s+becomes\s+([^.<]+)", raw)
    words_m = (
        re.search(r"(\d[\d,]*)\s+words\s+·\s+About\s+([^.<]+)\s+in full", raw)
        or doc_m
        or re.search(r"Here:\s+(\d[\d,]*)\s+words,\s+about\s+([^.<]+)", raw)
        or re.search(r"(\d[\d,]*)\s+words\s+·\s+(?:About\s+)?([^.<]+)", raw)
    )
    words = int(words_m[1].replace(",", "")) if words_m else 0
    reading_time = words_m[2].strip().rstrip(".") if words_m else (_minutes(words) if words else "")
    lines_m = re.search(r"(\d[\d,]*)\s+lines of source in\s+(\d[\d,]*)\s+files", raw)
    lines = int(lines_m[1].replace(",", "")) if lines_m else 0
    files = int(lines_m[2].replace(",", "")) if lines_m else 0
    commit_m = re.search(r"at commit\s+(?:<a[^>]*>)?<code>([0-9a-f]{7,40})</code>", raw)
    commit = commit_m[1] if commit_m else ""
    arrows_m = re.search(r"Of\s+(\d[\d,]*)\s+arrows?,\s+the syntax (?:resolves|proves)\s+(\d[\d,]*)", raw)
    total_arrows = int(arrows_m[1].replace(",", "")) if arrows_m else 0
    proved_arrows = int(arrows_m[2].replace(",", "")) if arrows_m else 0
    drawn_count = len(re.findall(r'<figure class="drawn"', raw))
    source_fig_count = len(re.findall(r'<figure id="f\d+"', raw))
    has_parts_svg = '<section class="parts" id="picture">' in raw
    verified = "No second reader" not in raw and ("checked" in raw.lower() or "supported" in raw.lower())
    title_m = re.search(r"<h1[^>]*>(.*?)</h1>", raw, re.DOTALL)
    h1 = html.unescape(re.sub(r"<[^>]+>", "", title_m[1]).strip()) if title_m else ""
    return {
        "h1": h1,
        "words": words,
        "reading_time": reading_time,
        "lines": lines,
        "files": files,
        "commit": commit,
        "total_arrows": total_arrows,
        "proved_arrows": proved_arrows,
        "figures": drawn_count + source_fig_count + (1 if has_parts_svg else 0),
        "drawn_figures": drawn_count,
        "source_figures": source_fig_count,
        "has_parts_diagram": has_parts_svg,
        "verified": verified,
        "size_kb": round(page.stat().st_size / 1024),
    }


def _extract_bundle_stats(bundle: Path, page: Path) -> tuple[str, dict, list[str], str, str]:
    stats = _extract_html_stats(page)
    kind = "repository" if (bundle / "code.json").exists() else "document"
    languages: list[str] = []
    repo = ""
    url = ""
    if kind == "repository":
        code = json.loads((bundle / "code.json").read_text(encoding="utf-8"))
        remote = code.get("remote") or ""
        tree = (code.get("tree") or "").strip("/")
        if remote:
            repo = re.sub(r"^github\.com/", "", remote)
            if tree:
                repo = f"{repo}/{tree}"
            url = f"https://{remote}" + (f"/tree/{code.get('commit') or 'HEAD'}/{tree}" if tree else "")
        if code.get("commit"):
            stats["commit"] = code["commit"][:10]
        lang_lines: dict[str, int] = {}
        src_files = [f for f in code.get("files", []) if f.get("k") == "source"]
        stats["files"] = len(src_files)
        stats["lines"] = sum(max(0, f.get("n", 0) - f.get("t", 0)) for f in src_files)
        for f in src_files:
            lg = f.get("l") or ""
            if lg:
                lang_lines[lg] = lang_lines.get(lg, 0) + max(0, f.get("n", 0) - f.get("t", 0))
        languages = [lg for lg, _ in sorted(lang_lines.items(), key=lambda kv: -kv[1])[:4]]
        if (bundle / "check.json").exists():
            try:
                checks = json.loads((bundle / "check.json").read_text(encoding="utf-8"))
                if isinstance(checks, list) and checks:
                    stats["verified"] = True
            except Exception:
                pass
    else:
        src = json.loads((bundle / "source.json").read_text(encoding="utf-8"))
        meta = src.get("meta") or {}
        url = meta.get("url") or (meta.get("docs") or [{}])[0].get("url", "")
        stats["source_words"] = meta.get("words", 0)
        stats["docs"] = len(meta.get("docs") or []) or 1
    return kind, stats, languages, repo, url


def _frame_16_10(im: Image.Image, bg: tuple[int, int, int]) -> Image.Image:
    """Fit a diagram cleanly inside a 960x600 (16:10) card with gentle padding."""
    W, H, pad = 960, 600, 22
    im = im.convert("RGB")
    im.thumbnail((W - 2 * pad, H - 2 * pad), Image.LANCZOS)
    canvas = Image.new("RGB", (W, H), bg)
    canvas.paste(im, ((W - im.width) // 2, (H - im.height) // 2))
    return canvas


def _render_previews(slugs: list[str]) -> None:
    PREVIEWS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for scheme, suffix, bg in (("light", "", (251, 250, 247)), ("dark", "-dark", (21, 20, 18))):
            ctx = browser.new_context(
                viewport={"width": 1240, "height": 900},
                color_scheme=scheme,
                device_scale_factor=1.5,
            )
            page = ctx.new_page()
            for slug in slugs:
                html_path = PAGES / f"{slug}.html"
                if not html_path.exists():
                    raise SystemExit(f"Missing page: {html_path}")
                page.goto(html_path.as_uri(), wait_until="load")
                page.wait_for_timeout(150)
                drawn = page.locator("figure.drawn .zoom").first
                parts = page.locator("#picture .pw").first
                if drawn.count():
                    drawn.scroll_into_view_if_needed()
                    raw = drawn.screenshot(type="png")
                    im = _frame_16_10(Image.open(io.BytesIO(raw)), bg)
                elif parts.count():
                    parts.scroll_into_view_if_needed()
                    raw = parts.screenshot(type="png")
                    im = _frame_16_10(Image.open(io.BytesIO(raw)), bg)
                else:
                    raw = page.screenshot(type="png")
                    im = Image.open(io.BytesIO(raw)).convert("RGB")
                    im.thumbnail((960, 600), Image.LANCZOS)
                out_path = PREVIEWS / f"{slug}{suffix}.webp"
                buf = io.BytesIO()
                im.save(buf, format="WEBP", quality=88, method=5)
                out_path.write_bytes(buf.getvalue())
                print(f"preview {out_path.relative_to(ROOT)} ({out_path.stat().st_size // 1024} KB)")
            ctx.close()
        browser.close()


def cmd_add(args: argparse.Namespace) -> int:
    bundle = Path(args.bundle).expanduser().resolve()
    brief_html = bundle / "brief.html"
    if not brief_html.exists():
        print(f"error: {brief_html} does not exist. Run `skimproof build {bundle}` first.", file=sys.stderr)
        return 1
    PAGES.mkdir(parents=True, exist_ok=True)
    dest = PAGES / f"{args.slug}.html"
    shutil.copy2(brief_html, dest)

    kind, stats, auto_langs, auto_repo, auto_url = _extract_bundle_stats(bundle, dest)
    languages = [x.strip() for x in args.languages.split(",") if x.strip()] if args.languages else auto_langs
    entry = {
        "slug": args.slug,
        "title": args.title,
        "kind": args.kind or kind,
        "category": args.category,
        "repo": args.repo or auto_repo,
        "url": args.url or auto_url,
        "languages": languages,
        "tagline": args.tagline,
        "page": f"demos/{args.slug}.html",
        "preview": f"catalog/{args.slug}.webp",
        "preview_dark": f"catalog/{args.slug}-dark.webp",
        "featured": bool(args.featured),
        "stats": stats,
    }
    if not args.no_preview:
        _render_previews([args.slug])

    entries = [e for e in _load_catalog() if e.get("slug") != args.slug]
    entries.append(entry)
    entries.sort(key=lambda e: (not e.get("featured", False), e.get("category", ""), e.get("title", "").lower()))
    _save_catalog(entries)
    print(f"onboarded {args.slug} -> {dest.relative_to(ROOT)} ({stats['words']:,} words, {stats['figures']} figures)")
    return 0


def cmd_preview(args: argparse.Namespace) -> int:
    entries = _load_catalog()
    slugs = [e["slug"] for e in entries] if args.all else args.slugs
    if not slugs:
        print("Specify one or more slugs or --all", file=sys.stderr)
        return 1
    _render_previews(slugs)
    return 0


def cmd_validate(_: argparse.Namespace) -> int:
    entries = _load_catalog()
    if not entries:
        print("error: demos/catalog.json is empty", file=sys.stderr)
        return 1
    seen: set[str] = set()
    errors: list[str] = []
    for e in entries:
        slug = e.get("slug", "")
        if not slug or slug in seen:
            errors.append(f"duplicate or empty slug: {slug!r}")
        seen.add(slug)
        page = PAGES / f"{slug}.html"
        if not page.exists():
            errors.append(f"{slug}: missing {page.relative_to(ROOT)}")
        else:
            raw = page.read_text(encoding="utf-8", errors="replace")
            if "<h1" not in raw or len(raw) < 10_000:
                errors.append(f"{slug}: page looks incomplete ({len(raw)} bytes)")
        for key in ("preview", "preview_dark"):
            rel = e.get(key, "")
            p = DEMOS / rel if rel else None
            if not p or not p.exists():
                errors.append(f"{slug}: missing preview {rel}")
        if not e.get("title") or not e.get("category") or not e.get("tagline"):
            errors.append(f"{slug}: missing title/category/tagline")
    if errors:
        for err in errors:
            print(f"error: {err}", file=sys.stderr)
        return 1
    print(f"ok: {len(entries)} catalog entries validated")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Manage the skimproof website catalog.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_add = sub.add_parser("add", help="Onboard a built .skim bundle into the catalog")
    p_add.add_argument("bundle", help="Path to built .skim bundle containing brief.html")
    p_add.add_argument("--slug", required=True, help="URL slug (e.g. firecracker, linux-io_uring)")
    p_add.add_argument("--title", required=True, help="Display title")
    p_add.add_argument("--category", required=True, help="Catalog category")
    p_add.add_argument("--tagline", required=True, help="Short 1-sentence description")
    p_add.add_argument("--kind", choices=["repository", "document"], default="")
    p_add.add_argument("--repo", default="", help="Override repo name (e.g. apache/kafka)")
    p_add.add_argument("--url", default="", help="Override source URL")
    p_add.add_argument("--languages", default="", help="Comma-separated languages override")
    p_add.add_argument("--featured", action="store_true", help="Highlight on homepage")
    p_add.add_argument("--no-preview", action="store_true", help="Skip Playwright screenshot generation")
    p_add.set_defaults(func=cmd_add)

    p_prev = sub.add_parser("preview", help="Generate light/dark preview thumbnails")
    p_prev.add_argument("slugs", nargs="*")
    p_prev.add_argument("--all", action="store_true")
    p_prev.set_defaults(func=cmd_preview)

    p_val = sub.add_parser("validate", help="Validate demos/catalog.json and all assets")
    p_val.set_defaults(func=cmd_validate)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
