"""Two commands, and an agent between them. The commands never call a model."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from . import __version__
from .api import bundle_name
from .bundle import SkimError
from .checks import has_ledger, risky
from .render import minutes

HINT = {
    "hedge": "a quote has a qualifier that the sentence lacks", "scope-drift": "the sentence can be broader than its quote", "negation": "the quote is negative and the sentence is not",
    "dense": "long statement", "risky-writeoff": "a limit is written off", "far-caveat": "a caution is far from its claim",
}
ABOUT = """Skim the text. Keep the proof.

  1. skimproof capture <link, file, or folder> -o <bundle>   a script: saves the text with numbered sentences, and writes task.md
  2. your agent follows task.md                              the only step with an LLM: reads, and writes brief.md
  3. skimproof build <bundle>                                a script: checks each statement against its quotes, and writes brief.html

The bundle is a new folder with any name. Without -o, it is <last part of the first source>.skim in the current directory.

The agent runs both commands. You only ask it: "Skim <link>"."""


def _path(text: str) -> Path:
    """A shell does not expand ~ in quotes, and then a folder with the name ~ appears."""
    return Path(text).expanduser()


def _n(n: int, what: str) -> str:
    return f"{n:,} {what}" + ("" if n == 1 else "s")


def _short(issues: list) -> list[str]:
    """Errors in full. Warnings in one line for each kind, so that a check costs few tokens."""
    out: list[str] = []
    kinds: dict[str, list] = {}
    for i in sorted(issues, key=lambda i: i.level != "error"):
        if i.level == "error":
            kinds.setdefault(f"error {i.code}", []).append(i)
        else:
            kinds.setdefault(i.code, []).append(i)
    for code, xs in kinds.items():
        if code.startswith("error "):
            out += [str(i) for i in xs[:40]] + ([f"  {len(xs) - 40} more {code[6:]} errors in checks.md"] if len(xs) > 40 else [])
            continue
        bits = []
        for i in xs[:24]:
            said = " ".join(re.findall(r"'[^']{1,24}'(?: \[\d+\])?", i.text)[:3]).replace("'", "") if code in ("hedge", "scope-drift") else "" if code in HINT else i.text[:90]
            bits.append(f"{i.where.replace('line ', 'L')}{' ' + said if said else ''}")
        out.append(f"{code} ({HINT[code]}): " if code in HINT else f"{code}: ")
        out[-1] += "; ".join(bits) + (f"; {len(xs) - 24} more in checks.md" if len(xs) > 24 else "")
    return out


def capture(ns: argparse.Namespace) -> int:
    from .ingest import ingest
    from .plan import budget, make

    d = ns.out or bundle_name(ns.source[0])
    src = ingest(ns.source, d, run_ocr=ns.ocr, storage_state=str(ns.storage_state) if ns.storage_state else None, force=ns.force)
    m = src["meta"]
    how = f"{len(m['docs'])} documents" if m.get("docs") else m["extractor"]
    print(f"{d}: {m['words']:,} words, {len(src['sentences']):,} sentences, {_n(len(src['figures']), 'figure')} ({how}; OCR: {', '.join(m['ocr']) or 'none'})")
    for x in m.get("docs", []):
        print(f"  {x['id']:4} {x['name']}: {x['words']:,} words, {_n(x['figures'], 'figure')} ({x['extractor']})" + (f" [{x['group']}]" if x.get("group") else ""))
    for x in m.get("docs") or [m]:
        v = x.get("skipped_visuals") or {}
        if v.get("small") or v.get("hidden") or v.get("duplicate"):
            print(f"  {x.get('id', '')} skipped images: {v.get('small', 0)} small, {v.get('hidden', 0)} hidden, {v.get('duplicate', 0)} repeated. Open the page if one can be a figure.")
        if x.get("unread_pages"):
            print(f"  {x.get('name', '')} {x['unread_pages']} pages are images that nothing could read. Install an OCR engine: skimproof[ocr].")
    if m.get("empty"):
        print(f"  empty, left out: {', '.join(m['empty'])}")
    for f in src["figures"]:
        if f.get("flags") or len(src["figures"]) <= 6:
            print(f"  {f['id']} {f['kind']} {f.get('state', 'no view')} {'; '.join(f.get('flags') or [])}".rstrip())
    print("\n".join(make(d, words=ns.words, purpose=ns.purpose, suggest_words=ns.suggest_words)))
    if not ns.words and not ns.suggest_words:
        n = budget(m["words"])
        print(f"Length: by content, with no word target. Only if the user wants a target, capture again with --force --words N. The size of this source suggests {n:,} ({minutes(n)}).")
    return 0


def build(d: Path, part: str = "") -> int:
    from . import api

    b = api.Bundle(d)
    if part:
        return _report(api.check(d, part))
    if not (d / "brief.md").exists() and not has_ledger(d):
        print(f"There is no {d / 'brief.md'} yet. An agent writes it, and this command only checks it. Tell your agent:")
        print("\n".join(f"  Follow {t.file.absolute()}" for t in b.tasks if not t.done))
        return 1
    r = api.build(b)
    open_ = [i for i in r.issues if i.code == "unverified"] if r.page else []
    _report([i for i in r.issues if i not in open_])
    if open_:
        print(f"{_n(len(open_), 'statement')} new or changed after the second reader. For a verdict, start one agent for each of these:")
        print("\n".join(f"  Follow {p.absolute()}" for p in sorted((d / "verify.d").glob("*.md"))))
    if not any(i.code == "json" for i in r.issues):
        print("\n".join(risky(d)) + "\n" if risky(d) else "", end="")
    if r.page is None:
        print("No page: an error stops it. Repair the errors, and run build again.")
    else:
        print(f"{r.page}: {r.source_words:,} words to {r.brief_words:,} ({minutes(r.source_words)} to {minutes(r.brief_words)})" + (f", target {r.target_words:,}" if r.target_words else ""))
    return 1 if r.errors else 0


def _report(issues: list) -> int:
    errors = [i for i in issues if i.level == "error"]
    print("\n".join(_short(issues)) or "no issues")
    print(f"{_n(len(errors), 'error')}, {_n(len(issues) - len(errors), 'warning')}")
    return 1 if errors else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="skimproof", description=ABOUT, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True, metavar="{capture,build}")
    a = sub.add_parser("capture", help="save the sources, and write the task for the agent")
    a.add_argument("source", nargs="+", help="a URL, an HTML, Markdown, or PDF file, a folder of them, or - for Markdown on standard input")
    a.add_argument("-o", "--out", type=_path, metavar="BUNDLE", help="the new folder to write, with any name (default: <last part of the first source>.skim)")
    a.add_argument("--for", dest="purpose", default="", help="who reads the brief, and what for")
    length = a.add_mutually_exclusive_group()
    length.add_argument("--words", type=int, default=0, metavar="N", help="aim for about N words in the final brief, at 238 words a minute (default: no target, the content decides)")
    length.add_argument("--suggest-words", action="store_true", help="use a word target based on source length and document count")
    a.add_argument("--storage-state", type=_path, metavar="FILE", help="Playwright storage state, for pages that need a sign-in")
    a.add_argument("--ocr", choices=["fast", "both", "none"], default="fast", help="text in images: one engine, two that check each other, or none")
    a.add_argument("--force", action="store_true", help="capture again into the same bundle, and keep the old one as <bundle>.old")
    a = sub.add_parser("build", help="check brief.md against its quotes, and write brief.html")
    a.add_argument("bundle", type=_path, help="the folder that capture wrote")
    a.add_argument("--part", default="", help=argparse.SUPPRESS)  # one part of a ledger, for a full proof of a large set
    ns = p.parse_args(argv)
    if ns.cmd == "capture" and ns.words < 0:
        p.error("--words cannot be negative")
    try:
        return capture(ns) if ns.cmd == "capture" else build(ns.bundle, ns.part)
    except SkimError as e:
        print(e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
