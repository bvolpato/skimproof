from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="skimproof", description="Skim the text. Keep the proof.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ingest", help="capture one or more URLs, HTML, Markdown, or PDF files into one bundle")
    a.add_argument("target", nargs="+")
    a.add_argument("-o", "--out", required=True, type=Path)
    a.add_argument("--no-ocr", action="store_true")
    a.add_argument("--storage-state", help="Playwright storage state file for signed-in pages")
    a.add_argument("--force", action="store_true", help="replace the capture in an existing bundle")
    for name, text in [("check", "run the deterministic checks"), ("pairs", "write the blind verification worksheet"), ("render", "write brief.html"), ("stats", "print counts"), ("todo", "list source sentences that nothing covers, the riskiest first"), ("figures", "list the figure views, with no text, for a blind reading")]:
        a = sub.add_parser(name, help=text)
        a.add_argument("bundle", type=Path)
        if name == "check":
            a.add_argument("--stage", choices=["ledger", "brief", "final"], default="final")
            a.add_argument("--json", action="store_true")
        if name == "render":
            a.add_argument("-o", "--out", type=Path)
            a.add_argument("--link-images", action="store_true", help="reference image files instead of embedding them")
    ns = p.parse_args(argv)
    if ns.cmd == "ingest":
        from .capture import ingest

        src = ingest(ns.target, ns.out, run_ocr=not ns.no_ocr, storage_state=ns.storage_state, force=ns.force)
        m = src["meta"]
        how = f"{len(m['docs'])} documents" if m.get("docs") else m["extractor"]
        print(f"{ns.out}: {m['words']} words, {len(src['sentences'])} sentences, {len(src['figures'])} figures ({how}; OCR: {', '.join(m['ocr']) or 'none'})")
        for x in m.get("docs", []):
            print(f"  {x['id']} {x['name']}: {x['words']} words, {x['figures']} figures ({x['extractor']})")
        for f in src["figures"]:
            print(f"  {f['id']} {f['kind']:<14} {f.get('state', 'no view')} {'; '.join(f.get('flags') or [])}")
        print(f"Next: `skimproof figures {ns.out}`. Look at the images before you read {ns.out / 'source.md'}.")
        return 0
    if ns.cmd == "check":
        from .checks import run

        issues = run(ns.bundle, ns.stage)
        if ns.json:
            print(json.dumps([i.__dict__ for i in issues], indent=1))
        else:
            for i in issues:
                print(i)
            e = sum(i.level == "error" for i in issues)
            print(f"{e} errors, {len(issues) - e} warnings")
        return 1 if any(i.level == "error" for i in issues) else 0
    if ns.cmd == "pairs":
        from .verify import write_pairs

        print(write_pairs(ns.bundle))
        return 0
    if ns.cmd == "render":
        from .render import render

        print(render(ns.bundle, ns.out, embed=not ns.link_images))
        return 0
    if ns.cmd == "figures":
        from .bundle import load

        for f in load(ns.bundle)["figures"]:
            for v in f.get("frames") or [f.get("view")]:
                print(f["id"], (ns.bundle.resolve() / v) if v else "no view")
        return 0
    if ns.cmd == "todo":
        from .checks import todo

        rows = todo(ns.bundle)
        for score, sid, why, text in rows:
            print(f"{score:.1f} {sid} [{why or 'plain'}] {text[:140]}")
        print(f"{len(rows)} uncovered sentences")
        return 0
    if ns.cmd == "stats":
        from .checks import stats

        print(json.dumps(stats(ns.bundle), indent=1))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
