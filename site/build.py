#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# ///
"""Build site/_out from site/ and demos/. Every example on the page comes from a committed demo bundle."""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "site" / "_out"
sys.path.insert(0, str(ROOT / "src"))

from skimproof.checks import PROSE, check_brief, check_ledger, expand, parse_brief, stats  # noqa: E402
from skimproof.render import TAGS, render  # noqa: E402
from skimproof.verify import _items, check_verdicts  # noqa: E402

RANK = {"must": 3, "should": 2, "could": 1}


def read(d: Path) -> tuple[dict, dict, list[dict], dict]:
    load = lambda n: json.loads((d / n).read_text(encoding="utf-8"))  # noqa: E731
    return load("source.json"), load("ledger.json"), parse_brief((d / "brief.md").read_text(encoding="utf-8")), load("blind.json")


def tiers(L: dict) -> dict[str, str]:
    out: dict[str, str] = {}
    for u in L["units"]:
        for a in u["anchors"]:
            if a.get("s") and RANK[u["tier"]] > RANK.get(out.get(a["s"], ""), 0):
                out[a["s"]] = u["tier"]
    return out


def example(d: Path) -> dict:
    """The data behind the source and brief columns."""
    src, L, brief, _ = read(d)
    units = {u["id"]: u for u in L["units"]}
    tier = tiers(L)
    off = {s: w["reason"] for w in L["writeoffs"] for s in expand(w["ids"])}
    verdict = {v["key"]: v for v in json.loads((d / "verify.json").read_text())}
    items = _items(brief, L, src)
    verdict = {x["key"]: verdict[x["key"]] for x in items}
    by_line = {x["line"]: verdict[x["key"]] for x in items}
    uses = {f["id"]: f for f in L["figures"]}
    views = {f["id"]: f"demos/{d.name}/{f['view']}" for f in src["figures"]}
    rows = []
    for b in brief:
        cs = [units[c] for c in b.get("cites", [])]
        proof = [{"u": u["id"], "q": a["quote"], "at": a.get("s") or f"{a['fig']} {a['layer']}"} for u in cs for a in u["anchors"]]
        base = {"s": [a["s"] for u in cs for a in u["anchors"] if a.get("s")], "f": [a["fig"] for u in cs for a in u["anchors"] if a.get("fig")],
                "proof": proof, "verdict": by_line.get(b["line"], {}).get("verdict", ""), "why": by_line.get(b["line"], {}).get("why", "")}
        if b["kind"] == "heading":
            rows.append({"k": "h", "t": b["text"]})
        elif b["kind"] == "figure":
            linked = [units[u] for u in uses[b["fig"]]["links"]]
            rows.append({**base, "k": "f", "t": b["text"], "src": views[b["fig"]], "f": [b["fig"]], "s": [a["s"] for u in linked for a in u["anchors"] if a.get("s")],
                         "proof": [{"u": "figure", "q": uses[b["fig"]]["reason"], "at": b["fig"]}]})
        elif b["kind"] in ("sentence", "code"):
            tag = next((x for t, x in ((t, name) for t, (name, _) in TAGS.items()) if any(u["type"] == t for u in cs)), "")
            rows.append({**base, "k": "c" if b["kind"] == "code" else "s", "t": b.get("rich", b["text"]), "tag": tag})
    return {
        "title": src["meta"]["title"],
        "stats": {**stats(d), "pairs": len(verdict), "supported": sum(v["verdict"] == "SUPPORTED" for v in verdict.values())},
        "source": [{"id": s["id"], "k": s["kind"], "t": s["text"], "tier": tier.get(s["id"], ""), "off": off.get(s["id"], "")} for s in src["sentences"]],
        "figures": [{"id": f["id"], "after": f["after"], "src": views[f["id"]], "use": uses[f["id"]]["use"], "why": uses[f["id"]]["reason"]} for f in src["figures"]],
        "brief": rows,
    }


def minimap(d: Path) -> dict:
    """One bar for each source sentence of a longer document: its length, and whether the brief rests on it."""
    src, L, brief, _ = read(d)
    cited = {c for b in brief for c in b.get("cites", []) if b["kind"] != "recall"}
    kept = {a["s"] for u in L["units"] if u["id"] in cited for a in u["anchors"] if a.get("s")}
    prose = [s for s in src["sentences"] if s["kind"] in PROSE]
    return {"title": src["meta"]["title"], "stats": stats(d), "kept": sum(s["id"] in kept for s in prose),
            "bars": [[min(len(s["text"].split()), 40), int(s["id"] in kept), s["block"]] for s in prose]}


def catches(d: Path) -> list[dict]:
    """Break the demo brief on purpose and record what the tool prints."""
    src, L, _, blind = read(d)
    # Bold is layout. The cards show and change the plain sentence.
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", (d / "brief.md").read_text(encoding="utf-8"))

    def run(brief_text: str, ledger: dict) -> list:
        b = parse_brief(brief_text)
        return [i for i in check_ledger(ledger, src, blind) + check_brief(b, ledger, src) if i.level == "error"]

    assert not run(text, L), "the demo itself must be clean"
    out = []

    def case(title: str, before: str, after: str, *, code: str, brief_text: str | None = None, ledger: dict | None = None) -> None:
        found = run(brief_text or text.replace(before, after), ledger or L)
        hit = next(i for i in found if i.code == code)
        out.append({"title": title, "before": before, "after": after, "code": hit.code, "where": hit.where, "says": hit.text, "by": "script"})

    case("A number changes", "cut median delay from 48 to 9 minutes", "cut median delay from 48 to 7 minutes", code="number")
    case("\"At least\" disappears", "rose from 61% to at least 93% every week", "rose from 61% to 93% every week", code="hedge")
    line = next(x for x in text.splitlines() if x.startswith("Not recommended for safety alerts."))
    case("A caution is left out", "Not recommended for safety alerts.", "", code="dropped-must", brief_text=text.replace(line + "\n", ""))
    bad = json.loads(json.dumps(L))
    for u in bad["units"]:
        for a in u["anchors"]:
            if a["quote"] == "38 of 40 delivered":
                a["quote"] = "27 of 40 delivered"
    case("A frame from mid-animation", "38 of 40 delivered", "27 of 40 delivered", code="anchor", ledger=bad)
    bad = json.loads(json.dumps(L))
    bad["writeoffs"] = [w for w in bad["writeoffs"] if "s0012" not in w["ids"]]
    case("A source sentence is skipped", "The table is computed on shore and refreshed once a day.", "", code="unaccounted", ledger=bad, brief_text=text)
    # A change of actor has no number and no qualifier, so the scripts pass it. The stale verdict is what stops it.
    before, after = "Each buoy uses a tide table", "The shore station uses a tide table"
    swapped = text.replace(before, after)
    assert swapped != text and not run(swapped, L)
    hit = next(i for i in check_verdicts(d, parse_brief(swapped), L, src) if i.code == "unverified")
    out.append({"title": "The wrong actor", "before": before, "after": after, "code": hit.code, "where": hit.where, "says": hit.text, "by": "reader"})
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("index.html", "catalog.html", "site.css", "site.js", "catalog.js", "favicon.svg", "og.png"):
        if (ROOT / "site" / name).exists():
            shutil.copy(ROOT / "site" / name, OUT / name)
    shutil.copytree(ROOT / "site" / "fonts", OUT / "fonts", dirs_exist_ok=True)
    for name in ("mark.svg", "mark-dark.svg", "repository.png", "repository-dark.png"):
        shutil.copy(ROOT / "assets" / name, OUT / name)
    if (ROOT / "demos" / "catalog.json").exists():
        shutil.copy(ROOT / "demos" / "catalog.json", OUT / "catalog.json")
    if (ROOT / "demos" / "catalog").is_dir():
        shutil.copytree(ROOT / "demos" / "catalog", OUT / "catalog", dirs_exist_ok=True)
    for d in sorted(p for p in (ROOT / "demos").iterdir() if (p / "ledger.json").exists()):
        shutil.copytree(d, OUT / "demos" / d.name, dirs_exist_ok=True)
        render(d, OUT / "demos" / f"{d.name}.html")
    for page in sorted((ROOT / "demos" / "pages").glob("*.html")):  # a page of a public repository, made once: the bundle has a copy of its code
        shutil.copy(page, OUT / "demos" / page.name)
    demo = ROOT / "demos" / "lanternfish"
    data = {"example": example(demo), "map": minimap(ROOT / "demos" / "omnisession-architecture"), "catches": catches(demo)}
    (OUT / "data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    (OUT / ".nojekyll").write_text("")
    print(OUT)


if __name__ == "__main__":
    main()
