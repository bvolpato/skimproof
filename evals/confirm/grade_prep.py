import json
import random
from pathlib import Path

READ = json.load(open("/tmp/skimproof-cread/plan.json"))
root = Path("/tmp/skimproof-cgrade")
key = {}
for i, d in enumerate("def"):
    o = root / d
    o.mkdir(parents=True, exist_ok=True)
    Q = json.load(open(f"/tmp/skimproof-c/q/{d}/questions.json"))
    arms = {a[i]: json.load(open(f"/tmp/skimproof-cread/{r}/{d}/answers.json")) for r, a in READ.items()}
    order = sorted(arms)
    random.Random(2026 + i).shuffle(order)
    key[d] = dict(zip("PQRST", order, strict=True))
    L = []
    for q in Q:
        L += [f"## {q['id']}", f"QUESTION: {q['question']}", f"KEY: {q['answer']}", f"ACCEPT: {q['accept']}", f"HALF: {q['partial']}"]
        labs = list("PQRST")
        random.Random("g" + q["id"]).shuffle(labs)
        L += [f"{x}: {arms[key[d][x]].get(q['id'], '(missing)')}" for x in labs] + [""]
    (o / "sheets.md").write_text("\n".join(L))
    print(d, {a: sum(str(v).strip().upper().startswith("NOT IN TEXT") for v in arms[a].values()) for a in "NORDF"}, {a: len(v) for a, v in arms.items()})
Path("/tmp/skimproof-c/grade-key.json").write_text(json.dumps(key))
s = Path("/tmp/skimproof-grade/GRADE.md").read_text().replace("a/, b/, and c/", "d/, e/, and f/").replace('{"a01"', '{"d01"')
(root / "GRADE.md").write_text(s)
