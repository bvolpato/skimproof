#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# ///
"""Build site/_out from site/ and demos/. Needs only the committed demo bundles."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "site" / "_out"
sys.path.insert(0, str(ROOT / "src"))


def galley(d: Path) -> dict:
    """The small data set behind the interactive source and brief columns."""
    from skimproof.checks import PROSE, parse_brief

    src = json.loads((d / "source.json").read_text())
    L = json.loads((d / "ledger.json").read_text())
    units = {u["id"]: u for u in L["units"]}
    rank = {"must": 3, "should": 2, "could": 1}
    tier: dict[str, str] = {}
    for u in L["units"]:
        for a in u["anchors"]:
            if a.get("s") and rank[u["tier"]] > rank.get(tier.get(a["s"], ""), 0):
                tier[a["s"]] = u["tier"]
    rows = []
    for b in parse_brief((d / "brief.md").read_text()):
        if b["kind"] == "heading":
            rows.append({"k": "h", "t": b["text"]})
        elif b["kind"] == "sentence":
            cs = [units[c] for c in b["cites"]]
            rows.append({"k": "s", "t": b["text"], "limit": any(u["type"] == "caveat" for u in cs),
                         "s": [a["s"] for u in cs for a in u["anchors"] if a.get("s")], "f": [a["fig"] for u in cs for a in u["anchors"] if a.get("fig")]})
    return {
        "title": src["meta"]["title"],
        "source": [{"id": s["id"], "k": s["kind"], "t": s["text"], "tier": tier.get(s["id"], "")} for s in src["sentences"] if s["kind"] in (*PROSE, "heading")],
        "figures": [{"id": f["id"], "after": f["after"], "src": f"demos/{d.stem}/{f['view']}", "use": next(x["use"] for x in L["figures"] if x["id"] == f["id"])} for f in src["figures"]],
        "brief": rows,
    }


def main() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    for name in ("index.html", "site.css", "site.js", "favicon.svg"):
        shutil.copy(ROOT / "site" / name, OUT / name)
    for d in sorted((ROOT / "demos").iterdir()):
        if not (d / "ledger.json").exists():
            continue
        dest = OUT / "demos" / d.stem
        shutil.copytree(d, dest)
        subprocess.run([sys.executable, "-m", "skimproof", "render", str(d), "-o", str(OUT / "demos" / f"{d.stem}.html")], check=True, env={**__import__("os").environ, "PYTHONPATH": str(ROOT / "src")})
    (OUT / "galley.json").write_text(json.dumps(galley(ROOT / "demos" / "lanternfish"), ensure_ascii=False))
    (OUT / ".nojekyll").write_text("")
    print(OUT)


if __name__ == "__main__":
    main()
