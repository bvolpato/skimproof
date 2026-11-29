"""Score the confirmatory test. Written before any answer, grade, or audit was read."""
import collections
import json
import random
import re
from pathlib import Path

C = Path("/tmp/skimproof-c")
K = json.load(open(C / "grade-key.json"))
AUD = json.load(open(C / "audit-plan.json"))
ARMS = "NORDF"
S, cat, imp, wrong = {a: {} for a in ARMS}, {}, {}, collections.Counter()
for d in "def":
    G = json.load(open(f"/tmp/skimproof-cgrade/{d}/grades.json"))
    Q = {q["id"]: q for q in json.load(open(C / f"q/{d}/questions.json"))}
    for q, g in G.items():
        cat[q], imp[q] = Q[q]["category"], Q[q]["importance"]
        for lab, arm in K[d].items():
            S[arm][q] = float(g[lab])
            wrong[arm] += lab in (g.get("wrong") or [])
qs = sorted(S["O"])


def mean(a, f=lambda q: True):
    v = [S[a][q] for q in qs if f(q)]
    return round(100 * sum(v) / len(v), 1) if v else None


def boot(x, y):
    rng = random.Random(11)
    z = [S[x][q] - S[y][q] for q in qs]
    b = sorted(100 * sum(rng.choice(z) for _ in z) / len(z) for _ in range(10000))
    return round(100 * sum(z) / len(z), 1), round(b[250], 1), round(b[9749], 1)


out = {"n_questions": len(qs), "answers": {a: mean(a) for a in ARMS}, "by_doc": {d: {a: mean(a, lambda q: q[0] == d) for a in ARMS} for d in "def"}}
out["by_category"] = {c: {a: mean(a, lambda q: cat[q] == c) for a in ARMS} for c in sorted(set(cat.values()))}
out["importance_3"] = {a: mean(a, lambda q: imp[q] == 3) for a in ARMS}
out["wrong_answers"] = {a: wrong[a] for a in ARMS}
out["diffs"] = {f"{x}-{y}": boot(x, y) for x, y in (("D", "O"), ("D", "R"), ("R", "O"))}

# audits: cell (doc, arm) -> {auditor: {sentence: verdict}}
cells = collections.defaultdict(dict)
for a, arms in AUD.items():
    for d, arm in zip("def", arms):
        cells[(d, arm)][a] = json.load(open(f"/tmp/skimproof-caudit/{a}/{d}/audit.json"))
BAD = {"SCOPE", "WRONG"}
tot = {m: {a: 0 for a in "ORD"} for m in ("any", "both", "wrong_any")}
sent = {a: 0 for a in "ORD"}
agree = [0, 0]
detail = []
for (d, arm), two in cells.items():
    names = sorted(two)
    text = {m[1]: m[2] for m in re.finditer(r"(?m)^(\d{3}) (.*)$", Path(f"/tmp/skimproof-caudit/{names[0]}/{d}/brief.md").read_text())}
    for n in text:
        v = [two[x].get(n, {}).get("v", "?") for x in names]
        if arm == "Z":
            continue
        if all(x == "POINTER" for x in v):
            continue
        sent[arm] += 1
        flags = [x in BAD for x in v]
        agree[0] += flags[0] == flags[1]
        agree[1] += 1
        tot["any"][arm] += any(flags)
        tot["both"][arm] += all(flags)
        tot["wrong_any"][arm] += "WRONG" in v
        if any(flags):
            detail.append((d, arm, n, v, text[n][:150], [two[x].get(n, {}).get("why", "") for x in names]))
out["sentences"], out["errors"] = sent, tot
out["errors_per_100"] = {m: {a: round(100 * tot[m][a] / sent[a], 1) for a in "ORD"} for m in tot}
out["auditor_agreement"] = round(agree[0] / agree[1], 3)

# sensitivity: planted sentences found, for each auditor
sens, misses = [], collections.Counter()
false_like = []
for d in "def":
    planted = json.load(open(f"/tmp/skimproof-cZ/{d}/planted.json"))
    for a, au in cells[(d, "Z")].items():
        text = {m[1]: m[2] for m in re.finditer(r"(?m)^(\d{3}) (.*)$", Path(f"/tmp/skimproof-caudit/{a}/{d}/brief.md").read_text())}
        flat = {n: re.sub(r"\W+", "", t).lower() for n, t in text.items()}
        hit = set()
        rows = set()
        for p in planted:
            k = re.sub(r"\W+", "", re.sub(r"^\s*[-*]\s|\*\*", "", p["after"])).lower()
            ns = [n for n, t in flat.items() if t and (t in k or k in t)]
            rows |= set(ns)
            ok = any(au.get(n, {}).get("v") in BAD for n in ns)
            hit.add(p["type"]) if ok else misses.update([p["type"]])
            if not ns:
                print("UNMATCHED", d, a, p["after"][:60])
        sens.append((d, a, len(hit), len(planted)))
        false_like.append((d, a, sum(v.get("v") in BAD for n, v in au.items() if n not in rows)))
out["sensitivity"] = {"by_cell": sens, "mean": round(sum(x[2] for x in sens) / sum(x[3] for x in sens), 3), "missed_by_type": dict(misses), "other_flags_in_Z": false_like}
json.dump(out, open(C / "scores.json", "w"), indent=1)
print(json.dumps(out, indent=1))
print("FLAGGED SENTENCES")
for x in detail:
    print(x)
