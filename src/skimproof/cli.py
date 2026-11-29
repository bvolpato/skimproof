from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__

HINT = {
    "hedge": "a quote has a qualifier that the sentence lacks", "scope-drift": "the sentence can be broader than its quote", "negation": "the quote is negative and the sentence is not",
    "dense": "long statement", "risky-writeoff": "a limit is written off", "far-caveat": "a caution is far from its claim",
}


def _short(issues: list) -> list[str]:
    """Errors in full. Warnings in one line for each kind, so that a check costs few tokens."""
    import re

    out = [str(i) for i in issues if i.level == "error"]
    kinds: dict[str, list] = {}
    for i in issues:
        if i.level != "error":
            kinds.setdefault(i.code, []).append(i)
    for code, xs in kinds.items():
        bits = []
        for i in xs[:24]:
            said = " ".join(re.findall(r"'([^']{1,24})'", i.text)[:3]) if code in ("hedge", "scope-drift") else "" if code in HINT else i.text[:90]
            bits.append(f"{i.where.replace('line ', 'L')}{' ' + said if said else ''}")
        out.append(f"{code} ({HINT[code]}): " if code in HINT else f"{code}: ")
        out[-1] += "; ".join(bits) + (f"; {len(xs) - 24} more" if len(xs) > 24 else "")
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="skimproof", description="Skim the text. Keep the proof.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ingest", help="capture one or more URLs, files, or folders into one bundle")
    a.add_argument("target", nargs="+", help="a URL, an HTML, Markdown, or PDF file, a folder of them, or - for Markdown on standard input")
    a.add_argument("-o", "--out", required=True, type=Path)
    a.add_argument("--ocr", choices=["fast", "both", "none"], default="fast", help="text in images: one engine, two engines that check each other, or none")
    a.add_argument("--no-ocr", action="store_true", help=argparse.SUPPRESS)
    a.add_argument("--storage-state", help="Playwright storage state file for signed-in pages")
    a.add_argument("--force", action="store_true", help="replace the capture in an existing bundle")
    for name, text in [("check", "run the deterministic checks"), ("pairs", "write the blind verification worksheet"), ("render", "write brief.html"), ("stats", "print counts"), ("todo", "list source sentences that nothing covers, the riskiest first"), ("outline", "list the documents and headings with their sentence ranges and word counts"), ("plan", "split a large source among readers, with a task file for each"), ("join", "join what the readers wrote"), ("figures", "list the figure views, with no text, for a blind reading")]:
        a = sub.add_parser(name, help=text)
        a.add_argument("bundle", type=Path)
        if name == "check":
            a.add_argument("--stage", choices=["auto", "ledger", "brief", "final"], default="auto")
            a.add_argument("--json", action="store_true")
            a.add_argument("--all", action="store_true", help="print each issue, also when there are many of one kind")
        if name in ("check", "todo"):
            a.add_argument("--part", default="", help="check one part in ledger.d alone")
        if name == "plan":
            a.add_argument("--for", dest="purpose", default="", help="who reads the brief, and what for")
            a.add_argument("--words", type=int, default=0, help="words of the whole brief")
            a.add_argument("--part", type=int, default=0, help="words for one reader")
        if name == "pairs":
            a.add_argument("--split", type=int, default=0, metavar="N", help="write files of at most N pairs, so that several agents can check")
            a.add_argument("--new", action="store_true", help="only statements that have no passing verdict yet")
        if name == "render":
            a.add_argument("-o", "--out", type=Path)
            a.add_argument("--link-images", action="store_true", help="reference image files instead of embedding them")
    ns = p.parse_args(argv)
    if ns.cmd == "ingest":
        from .capture import ingest

        src = ingest(ns.target, ns.out, run_ocr=False if ns.no_ocr else ns.ocr, storage_state=ns.storage_state, force=ns.force)
        m = src["meta"]
        how = f"{len(m['docs'])} documents" if m.get("docs") else m["extractor"]
        print(f"{ns.out}: {m['words']} words, {len(src['sentences'])} sentences, {len(src['figures'])} figures ({how}; OCR: {', '.join(m['ocr']) or 'none'})")
        for x in m.get("docs", []):
            print(f"  {x['id']:4} {x['name']}: {x['words']} words, {x['figures']} figures ({x['extractor']})" + (f" [{x['group']}]" if x.get("group") else ""))
        for x in m.get("docs") or [m]:
            v = x.get("skipped_visuals") or {}
            if v.get("small") or v.get("hidden") or v.get("duplicate"):
                print(f"  {x.get('id', '')} skipped images: {v.get('small', 0)} small, {v.get('hidden', 0)} hidden, {v.get('duplicate', 0)} repeated. Open the page if one can be a figure.")
        for x in m.get("docs") or [m]:
            if x.get("unread_pages"):
                print(f"  {x.get('name', '')} {x['unread_pages']} pages are images that nothing could read. Install an OCR engine: skimproof[ocr].")
        if m.get("empty"):
            print(f"  empty, left out: {', '.join(m['empty'])}")
        for f in src["figures"]:
            if f.get("flags") or len(src["figures"]) <= 6:
                print(f"  {f['id']} {f['kind']} {f.get('state', 'no view')} {'; '.join(f.get('flags') or [])}".rstrip())
        from .plan import make

        print("\n".join(make(ns.out))) if not m.get("docs") or m["words"] < 20_000 else print(f"Large set. Next: skimproof plan {ns.out} --for \"who reads it, and what for\"")
        return 0
    if ns.cmd == "plan":
        from .plan import PART, make

        print("\n".join(make(ns.bundle, ns.part or PART, ns.words, ns.purpose)))
        return 0
    if ns.cmd == "join":
        from .plan import join

        print(join(ns.bundle))
        return 0
    if ns.cmd == "check":
        from .checks import run

        issues = run(ns.bundle, ns.stage, ns.part)
        if ns.json:
            print(json.dumps([i.__dict__ for i in issues], indent=1))
        else:
            print("\n".join(map(str, issues) if ns.all else _short(issues)))
            e = sum(i.level == "error" for i in issues)
            print(f"{e} errors, {len(issues) - e} warnings")
            if ns.stage == "auto" and not ns.part:
                from .checks import risky

                for line in risky(ns.bundle):
                    print(line)
        return 1 if any(i.level == "error" for i in issues) else 0
    if ns.cmd == "pairs":
        from .verify import write_pairs

        print(write_pairs(ns.bundle, ns.split, ns.new))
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

        rows = todo(ns.bundle, ns.part)
        for score, sid, why, text in rows:
            print(f"{score:.1f} {sid} [{why or 'plain'}] {text[:140]}")
        print(f"{len(rows)} uncovered sentences")
        return 0
    if ns.cmd == "outline":
        from .bundle import outline

        print("\n".join(outline(ns.bundle)))
        return 0
    if ns.cmd == "stats":
        from .checks import stats

        print(json.dumps(stats(ns.bundle), indent=1))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
