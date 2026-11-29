"""Build blind reader and auditor packets for the confirmatory test. Run after all arms are final."""
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, "/tmp/skimproof-frozen/src")
from skimproof.text import split_sentences  # noqa: E402

C = Path("/tmp/skimproof-c")
PATH = {
    "O": lambda d: C / f"o/{d}/O.md",
    "R": lambda d: C / f"o/{d}/R.md",
    "D": lambda d: Path(f"/tmp/skimproof-cD/{d}.skim/brief.md"),
    "Z": lambda d: Path(f"/tmp/skimproof-cZ/{d}/Z.md"),
    "F": lambda d: C / f"{d}.skim/source.md",
}
READ = {"R1": "NOR", "R2": "ORD", "R3": "RDF", "R4": "DFN", "R5": "FNO"}
AUDIT = {"A1": "ORD", "A2": "RDZ", "A3": "DZO", "A4": "ZOR", "B1": "RZO", "B2": "ODR", "B3": "ZRD", "B4": "DOZ"}
DOCS = "def"


def clean(t, arm):
    if arm == "D":
        t = re.sub(r"(?ms)^## Check yourself.*", "", t)
        t = re.sub(r"\s*\[(?:u\d+[a-z]?)(?:[ ,]+u\d+[a-z]?)*\]\s*$", "", t, flags=re.M)
    return re.sub(r"\s*\[u\d+[^\]]*\]", "", t)


def figs(d):
    return {f["id"]: f for f in json.loads((C / f"{d}.skim/source.json").read_text())["figures"]}


def number(t):
    """Numbered sentences, the same way for each arm."""
    out, n, code, buf = [], 0, False, []
    for line in t.splitlines():
        s = line.strip()
        if s.startswith("```"):
            if code:
                n += 1
                out.append(f"{n:03} CODE: " + " / ".join(buf))
                buf = []
            code = not code
            continue
        if code:
            buf.append(s)
            continue
        if not s or re.match(r"^\|[-: |]+\|$", s):
            continue
        if s.startswith("#"):
            out.append("-- heading: " + s.lstrip("# "))
            continue
        m = re.match(r"!\[([^\]]*)\]\((f\d+)\)", s)
        if m:
            n += 1
            out.append(f"{n:03} FIGURE {m[2]}: {m[1]}")
            continue
        s = re.sub(r"^(?:[-*]|\d+[.)]) |\*\*", "", s).strip("| ")
        for x in split_sentences(s):
            n += 1
            out.append(f"{n:03} {x}")
    return out, n


root = Path("/tmp/skimproof-cread")
for r, arms in READ.items():
    for d, arm in zip(DOCS, arms, strict=True):
        o = root / r / d
        (o / "img").mkdir(parents=True, exist_ok=True)
        shutil.copy(C / f"q/{d}/questions-only.md", o / "questions.md")
        if arm == "N":
            (o / "text.md").write_text("(no text)\n")
            continue
        t = clean(PATH[arm](d).read_text(), arm)
        F = figs(d)

        def put(rel, o=o, d=d):
            n = rel.replace("/", "-")
            shutil.copy(C / f"{d}.skim" / rel, o / "img" / n)
            return str(o / "img" / n)

        if arm == "F":
            t = re.sub(r"(?m)^> (link candidates|numbers that no sentence).*\n", "", t)
            t = re.sub(r"figures/f\d+/[\w.-]+\.png", lambda m: put(m[0]), t)
        else:
            t = re.sub(r"(?m)^!\[([^\]]*)\]\((f\d+)\).*$", lambda m: f"![{m[1]}]({put(F[m[2]]['view'])})" if F.get(m[2], {}).get("view") else m[0], t)
        (o / "text.md").write_text(t)
(root / "plan.json").write_text(json.dumps(READ))

aroot = Path("/tmp/skimproof-caudit")
counts = {}
for a, arms in AUDIT.items():
    for d, arm in zip(DOCS, arms, strict=True):
        o = aroot / a / d
        o.mkdir(parents=True, exist_ok=True)
        shutil.copy(C / f"{d}.skim/source.md", o / "source.md")
        if (C / f"{d}.skim/figures").exists():
            shutil.copytree(C / f"{d}.skim/figures", o / "figures", dirs_exist_ok=True)
        lines, n = number(clean(PATH[arm](d).read_text(), arm))
        (o / "brief.md").write_text("\n".join(lines))
        counts[f"{d}{arm}"] = n
Path("/tmp/skimproof-c/audit-plan.json").write_text(json.dumps(AUDIT))
print(counts)
