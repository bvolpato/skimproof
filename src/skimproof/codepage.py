"""What the page of a repository has and a page of documents has not: the picture of the parts, snippets, flows, and what was not read."""

from __future__ import annotations

import html
import re
from collections import Counter, defaultdict
from pathlib import Path

from .codecheck import spread
from .codemap import Code
from .codeplan import outline, part_of

e = html.escape
SHOWN = 18  # lines of a snippet
HOW = {
    "proved": ("proved", "Static analysis resolved this call to the cited target."),
    "name": ("name match", "The name appears at the cited site. Static analysis could not confirm this link."),
    "inferred": ("inferred", "The writer inferred the connection between the two cited locations."),
}


def place(a: dict) -> str:
    return f"{a['code']}:{a['a']}" + (f"-{a['b']}" if a["b"] > a["a"] else "") + (f" sets {a['value']}" if a.get("value") else "")


def snippet(code: Code, a: dict, mark: str = "") -> str:
    if a["a"] == a["b"]:  # one line of a signature says little
        n = len(code.lines(a["code"]))
        a = {**a, "b": min(n, a["b"] + 4)} if any(y["start"] == a["a"] for y in code.by_path.get(a["code"], [])) else a
        a["quote"] = code.text(a["code"], a["a"], a["b"])
    u = code.link(a["code"], a["a"], a["b"])
    head = f'<a href="{e(u)}">{e(place(a))}</a>' if u else f"<span>{e(place(a))}</span>"
    if not code.data.get("snippets", True):
        return f'<p class="sn">{head}</p>'
    rows = a["quote"].split("\n")
    while rows and not rows[-1].strip():
        rows.pop()
    pad = min((len(x) - len(x.lstrip()) for x in rows if x.strip()), default=0)
    lines = [f'<i>{n}</i>{_mark(x[pad:], mark)}' for n, x in enumerate(rows, a["a"])]
    more = ""
    if len(lines) > SHOWN + 1:
        rest = "\n".join(lines[SHOWN:])
        more = f'<details><summary>Show {len(lines) - SHOWN} more lines</summary><pre class="qc code">{rest}</pre></details>'
        lines = lines[:SHOWN]
    body = "\n".join(lines)
    return f'<div class="sn">{head}<pre class="qc code">{body}</pre>{more}</div>'


def _mark(line: str, name: str) -> str:
    out = e(line)
    return re.sub(rf"(?<![\w$])({re.escape(e(name))})(?![\w$])", r"<b>\1</b>", out, count=1) if name else out


def step(b: dict, rich) -> str:
    s, how = b["step"], b.get("how", "")
    name, tip = HOW.get(how, ("", ""))
    sign = "⇢" if how == "inferred" else "→"
    def end(part: str, symbol: str) -> str:
        return (f"<span class=pt>{e(re.sub(r'[*]', '', part).strip())}</span> " if part.strip() else "") + f'<code class="k">{e(symbol)}</code>'
    return f'<span class="hop">{end(s["a"], s["s"])} <span class="ar {how}" title="{e(tip)}">{sign}</span> {end(s["b"], s["t"])}</span> {rich(s["text"])}' + (f' <span class="how {how}" title="{e(tip)}">{name}</span>' if how and how != "proved" else "")


# ---------------------------------------------------------------- the picture: a script counts the calls and draws them


def links(code: Code, home: dict[str, str]) -> dict[tuple[str, str], list[list]]:
    out: dict[tuple[str, str], list[list]] = defaultdict(list)
    for row in code.edges:
        if row[4] != "proved":
            continue
        a, b = home.get(row[1]), home.get(code.defs[row[3]]["path"])
        if a and b and a != b:
            out[a, b].append(row)
    return out


def _layers(names: list[str], w: Counter, starts: Counter | None = None) -> list[list[str]]:
    """Callers above what they call, and the part where most flows start on top: others also call its helpers. A call against this order is drawn as a curve at the side."""
    starts = starts or Counter()
    first = max(starts.values(), default=0)
    left, order = list(names), []
    while left:  # the next one is called the least by the others, for what it calls
        def rank(n: str) -> tuple[float, int]:
            into = sum(w[m, n] for m in left if m != n)
            outof = sum(w[n, m] for m in left if m != n)
            return ((into / (into + outof + 0.5) if into or outof else 2) - (0.5 * starts[n] / first if first else 0), names.index(n))
        n = min(left, key=rank)
        order.append(n)
        left.remove(n)
    at = {n: i for i, n in enumerate(order)}
    depth = dict.fromkeys(order, 0)
    strong = max(w.values(), default=0) * 0.06
    for n in order:
        for m in order:
            if at[m] > at[n] and w[n, m] > strong:
                depth[m] = max(depth[m], depth[n] + 1)
    rows: list[list[str]] = []
    for k in range(max(depth.values(), default=0) + 1):
        row = [n for n in order if depth[n] == k]
        for i in range(0, len(row), 3):
            rows.append(row[i : i + 3])
    while len(rows) > 5:  # join the two smallest neighbors that still fit in one row
        i = min(range(len(rows) - 1), key=lambda i: len(rows[i]) + len(rows[i + 1]))
        if len(rows[i]) + len(rows[i + 1]) > 3:
            break
        rows[i : i + 2] = [rows[i] + rows[i + 1]]
    for _ in range(4):
        for k in range(1, len(rows)):
            spot = {n: (i + 0.5) / len(rows[k - 1]) for i, n in enumerate(rows[k - 1])}
            def mean(n: str, spot: dict = spot) -> float:
                near = [(spot[m], w[m, n] + w[n, m]) for m in spot if w[m, n] + w[n, m]]
                return sum(x * y for x, y in near) / sum(y for _, y in near) if near else 0.5
            rows[k].sort(key=mean)
    return rows


def _drawn(names: list[str], w: Counter, steps: set[tuple[str, str]]) -> tuple[list[tuple[str, str]], dict[str, int]]:
    """The links to draw: those of the flows, and then the strongest. And the parts that most others call, with how many do. The table below the picture has all links."""
    top = max(w.values(), default=1)
    edges = {k: n for k, n in w.items() if n >= max(2, 0.02 * top)}
    callers = Counter(b for _, b in edges)
    into, outof = Counter(), Counter()
    for (a, b), n in edges.items():
        into[b] += n
        outof[a] += n
    base = {m: callers[m] for m in names if len(names) > 4 and callers[m] >= max(4, 0.6 * (len(names) - 1)) and into[m] > 1.5 * outof[m]}
    base = dict(sorted(base.items(), key=lambda kv: -kv[1])[: len(names) // 3])
    most = max(6, round(1.4 * len(names)))
    keep = [k for k, _ in w.most_common() if k in steps]
    hops = [k for k in steps if not w[k]]
    few = len(edges) <= most
    for (a, c), n in sorted(edges.items(), key=lambda kv: -kv[1]):
        # A link that two stronger ones already show by a part between them, and one of many to a part that most call.
        if (a, c) in keep:
            continue
        between = not few and any(min(edges.get((a, m), 0), edges.get((m, c), 0)) > n for m in names if m not in (a, c))
        if few or len(keep) + len(hops) < most and not between and (c not in base or sum(k[1] == c for k in keep) < 2):
            keep.append((a, c))
    for m in names:  # no part stands alone if the code or a flow links it
        if not any(m in k for k in [*keep, *hops]):
            keep += [k for k, _ in w.most_common() if m in k][:1]
    return keep, base


def picture(code: Code, o: dict, brief: list[dict], slug: dict[str, str]) -> str:
    home = part_of(o, code)
    names = [x["name"] for x in o["parts"]]
    does = {x["name"]: str(x.get("does") or "").replace("`", "") for x in o["parts"]}
    lk = links(code, home)
    w: Counter = Counter({k: len(v) for k, v in lk.items()})
    steps = set()
    for b in brief:
        if (s := b.get("step")) and b.get("how"):
            a, z = (re.sub(r"[*]", "", s[k]).strip() for k in ("a", "b"))
            if a in names and z in names and a != z:
                steps.add((a, z))
    hops = sorted(k for k in steps if not w[k])
    top = max(w.values(), default=1)
    keep, base = _drawn(names, w, steps)
    starts = Counter(home.get(code.find(str(f.get("start", "")).partition(":")[0]), "") for f in o.get("flows", []) if isinstance(f, dict))
    rows = _layers(names, Counter({k: w[k] or 0.12 * top for k in [*w, *hops]}), Counter({k: n for k, n in starts.items() if k}))
    W, H, GX, GY, M = 184, 78, 20, 60, 44
    width = max(len(r) for r in rows) * (W + GX) - GX + 2 * M
    width = max(width, 640)
    height = len(rows) * (H + GY) - GY + 24
    pos: dict[str, tuple[float, float]] = {}
    for i, row in enumerate(rows):
        x0 = (width - (len(row) * (W + GX) - GX)) / 2
        for j, n in enumerate(row):
            pos[n] = (x0 + j * (W + GX), 12 + i * (H + GY))
    lines = Counter()
    for f in code.data["files"]:
        if f["p"] in home and f["k"] == "source":
            lines[home[f["p"]]] += f["n"] - f["t"]
    out_of, into = defaultdict(list), defaultdict(list)
    drawn = [(k, w[k], "c") for k in keep] + [(k, 0, "i") for k in hops if k not in keep]
    for (a, b), _, _ in drawn:
        if pos[b][1] > pos[a][1]:
            out_of[a].append(b)
            into[b].append(a)
    def hits(a: str, b: str, x1: float, y1: float, bend: float, x2: float, y2: float) -> bool:
        """Does the curve pass behind another box?"""
        for k in range(1, 24):
            u, v = k / 24, 1 - k / 24
            x = v**3 * x1 + 3 * v * v * u * x1 + 3 * v * u * u * x2 + u**3 * x2
            y = v**3 * y1 + 3 * v * v * u * (y1 + bend) + 3 * v * u * u * (y2 - bend) + u**3 * y2
            if any(m not in (a, b) and bx - 5 < x < bx + W + 5 and by - 5 < y < by + H + 5 for m, (bx, by) in pos.items()):
                return True
        return False

    paths = []
    for (a, b), n, kind in drawn:
        (ax, ay), (bx, by) = pos[a], pos[b]
        tip = f"{a} to {b}: {n} calls" if n else f"{a} to {b}: in a flow below, and the syntax does not prove it"
        width_ = 1.1 + 1.9 * (n / top) ** 0.5 if n else 1.1
        if by > ay:
            p, q = sorted(out_of[a], key=lambda m: pos[m][0]), sorted(into[b], key=lambda m: pos[m][0])
            x1, x2 = ax + W * (p.index(b) + 1) / (len(p) + 1), bx + W * (q.index(a) + 1) / (len(q) + 1)
            y1, y2 = ay + H, by - 3
            mid = (y2 - y1) * 0.5
            if hits(a, b, x1, y1, mid, x2, y2):  # go around the boxes between
                side = M / 2 if (x1 + x2) / 2 < width / 2 else width - M / 2
                d = f"M{x1:.0f},{y1:.0f} C{x1:.0f},{y1 + 34:.0f} {side:.0f},{y1 + 10:.0f} {side:.0f},{y1 + 62:.0f} L{side:.0f},{y2 - 62:.0f} C{side:.0f},{y2 - 10:.0f} {x2:.0f},{y2 - 34:.0f} {x2:.0f},{y2:.0f}"
            else:
                d = f"M{x1:.0f},{y1:.0f} C{x1:.0f},{y1 + mid:.0f} {x2:.0f},{y2 - mid:.0f} {x2:.0f},{y2:.0f}"
        elif by == ay:
            right = bx > ax
            x1, x2 = (ax + W, bx - 3) if right else (ax, bx + W + 3)
            y = ay + H * (0.36 if right else 0.64)
            near = abs(x2 - x1) < GX + 8
            bow = 0 if near else 30 if right else -30
            d = f"M{x1:.0f},{y:.0f} L{x2:.0f},{y:.0f}" if near else f"M{ax + W / 2:.0f},{(ay if right else ay + H):.0f} C{ax + W / 2:.0f},{(ay - bow if right else ay + H - bow):.0f} {bx + W / 2:.0f},{(by - bow if right else by + H - bow):.0f} {bx + W / 2:.0f},{(by - 3 if right else by + H + 3):.0f}"
        else:  # against the order, from the top of one box to the bottom of the other
            x1, x2, y1, y2 = ax + W * 0.94, bx + W * 0.94, ay, by + H + 3
            if ax + W / 2 > bx + W:  # the other corner is nearer
                x1 = ax + W * 0.06
            lift = (y1 - y2) * 0.5
            if hits(a, b, x1, y1, -lift, x2, y2):
                side = 10 if (x1 + x2) / 2 < width / 2 else width - 10
                d = f"M{x1:.0f},{y1:.0f} C{x1:.0f},{y1 - 34:.0f} {side:.0f},{y1 - 10:.0f} {side:.0f},{y1 - 62:.0f} L{side:.0f},{y2 + 62:.0f} C{side:.0f},{y2 + 10:.0f} {x2:.0f},{y2 + 34:.0f} {x2:.0f},{y2:.0f}"
            else:
                d = f"M{x1:.0f},{y1:.0f} C{x1:.0f},{y1 - lift:.0f} {x2:.0f},{y2 + lift:.0f} {x2:.0f},{y2:.0f}"
        paths.append(f'<path class="e {kind}" data-a="{e(a)}" data-b="{e(b)}" d="{d}" style="stroke-width:{width_:.1f}" marker-end="url(#ah)"><title>{e(tip)}</title></path>')
    boxes = []
    for n in names:
        x, y = pos[n]
        small = _fit(does[n], 29, 2 if n in base else 3) + ([f"called by {base[n]} of {len(names) - 1} parts"] if n in base else [])
        boxes.append(f'<a href="#{slug.get(n, "the-parts")}" class="b" data-n="{e(n)}"><rect x="{x:.0f}" y="{y:.0f}" width="{W}" height="{H}" rx="9"/><text class="t" x="{x + 12:.0f}" y="{y + 20:.0f}">{e(n)}</text><text class="l" x="{x + W - 10:.0f}" y="{y + 20:.0f}">{_k(lines[n])}</text>' + "".join(f'<text class="{"d u" if n in base and i == len(small) - 1 else "d"}" x="{x + 12:.0f}" y="{y + 37 + 14 * i:.0f}">{e(s)}</text>' for i, s in enumerate(small)) + f"<title>{e(n)}: {e(does[n])} {lines[n]:,} lines.</title></a>")
    rest = "".join(f"<tr><td>{e(a)}</td><td>{e(b)}</td><td>{len(v)}</td><td>{_example(code, v[0])}</td></tr>" for (a, b), v in sorted(lk.items(), key=lambda kv: -len(kv[1]))) + "".join(f"<tr><td>{e(a)}</td><td>{e(b)}</td><td>not proved</td><td>a step of a flow below</td></tr>" for (a, b) in hops)
    total = len(lk) + len(hops)
    return f"""<section class="parts" id="picture"><div class="mh"><b>The parts, and who calls whom</b><span class="key"><i class="ln"></i>calls resolved from syntax</span>{'<span class="key"><i class="ln d"></i>a link that a flow shows</span>' if hops else ''}</div>
<div class="pw"><svg viewBox="0 0 {width:.0f} {height:.0f}" role="img" aria-label="The parts of {e(code.data['name'])} and the calls between them"><defs><marker id="ah" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse" markerUnits="userSpaceOnUse"><path d="M0,0.6 L8,4 L0,7.4 z"/></marker></defs>{''.join(paths)}{''.join(boxes)}</svg></div>
<details><summary>A script counted these calls. {f"The picture has {len(drawn)} of {total} links, and this table has all" if len(drawn) < total else f"All {total} links"}, each with an example</summary><div class="tw"><table><thead><tr><th>From</th><th>To</th><th>Calls</th><th>Example</th></tr></thead><tbody>{rest}</tbody></table></div></details></section>"""


def _k(n: int) -> str:
    return f"{n / 1e6:.1f}M" if n >= 999_500 else f"{n / 1000:.0f}k" if n >= 9_500 else f"{n / 1000:.1f}k" if n >= 1_000 else str(n)


def _fit(text: str, n: int, most: int = 2) -> list[str]:
    words, rows = text.rstrip(".").split(), [""]
    for x in words:
        if len(rows[-1]) + len(x) + 1 <= n:
            rows[-1] = f"{rows[-1]} {x}".strip()
        elif len(rows) < most:
            rows.append(x)
        else:
            rows[-1] = rows[-1][: n - 1].rstrip(",;") + "…"
            break
    return [r for r in rows if r]


def _example(code: Code, row: list) -> str:
    y = code.defs[row[3]]
    who = code.defs[row[0]]["name"] if row[0] >= 0 else "(file)"
    u = code.link(row[1], row[2])
    at = f"{row[1]}:{row[2]}"
    return f'<code>{e(who)}</code> → <code>{e(y["name"])}</code> ' + (f'<a href="{e(u)}">{e(at)}</a>' if u else e(at))


# ---------------------------------------------------------------- what was read, and what was not


def coverage(code: Code, o: dict, brief: list[dict]) -> str:
    home = part_of(o, code)
    seen = spread(brief)
    info = code.files
    by: dict[str, list[str]] = defaultdict(list)
    for p in home:
        if info[p]["k"] == "source":
            by[home[p]].append(p)
    size = {p: max(1, info[p]["n"] - info[p]["t"]) for p in info}
    longest = max((sum(size[p] for p in ps) for ps in by.values()), default=1)
    rows = []
    for x in o["parts"]:
        ps = sorted(by.get(x["name"], []), key=lambda p: (p not in seen, -size[p]))
        if not ps:
            continue
        total = sum(size[p] for p in ps)
        hit = [p for p in ps if p in seen]
        stops, at = [], 0.0
        for p in ps:
            w = 100 * size[p] / total
            stops.append(f"var(--{'keep' if p in seen else 'off'}) {at:.2f}% {at + w:.2f}%")
            at += w
        away = [p for p in ps if p not in seen]
        listed = "".join(f"<p>{_file(code, p)} <span>{info[p]['n']:,} lines</span></p>" for p in away[:60]) + (f"<p>and {len(away) - 60} more</p>" if len(away) > 60 else "")
        rows.append(f'<details class="cv"><summary><b>{e(x["name"])}</b><span>{len(hit)} of {len(ps)} files cited, {total:,} lines</span><i style="width:{max(4, 100 * total / longest):.1f}%;background:linear-gradient(to right,{",".join(stops)})"></i></summary>{listed or "<p>All files are cited.</p>"}</details>')
    aside = o.get("set_aside") or []
    out = ['<div class="mh"><b>The source, file by file</b><span class="key"><i class="k"></i>cited here</span><span class="key"><i></i>not cited</span></div>', *rows]
    if aside:
        items = []
        for x in aside:
            gs = [x["files"]] if isinstance(x.get("files"), str) else x.get("files", [])
            items.append(f"<p><code>{e(', '.join(gs))}</code> {e(str(x.get('why') or ''))}</p>")
        out.append(f'<details><summary>Set aside <span>{len(aside)}</span></summary>{"".join(items)}</details>')
    v = code.data["vendored"]
    if v:
        trs = "".join(f"<tr><td>{_vendor(code, x)}</td><td>{e(x['version'])}</td><td>{f"{x['lines']:,} {e(x['lang'])}" if x['lines'] else ''}</td><td>{f"{x['used']} file{'s' * (x['used'] != 1)}" if x['used'] else 'no import found'}</td><td>{', '.join(_at(code, u) for u in x['uses'][:2])}</td></tr>" for x in v)
        out.append(f'<details><summary>Vendored code, not read <span>{len(v)} package{"s" * (len(v) != 1)}, {sum(x["lines"] for x in v):,} lines</span></summary><div class="tw"><table><thead><tr><th>Package</th><th>Version</th><th>Lines</th><th>Imported by</th><th>For example</th></tr></thead><tbody>{trs}</tbody></table></div></details>')
    for kind, name in (("example", "Examples"), ("generated", "Generated code, not read"), ("test", "Test files")):
        fs = [f for f in code.data["files"] if f["k"] == kind]
        if fs:
            out.append(f'<details><summary>{name} <span>{len(fs)} file{"s" * (len(fs) != 1)}, {sum(f["n"] for f in fs):,} lines</span></summary>' + "".join(f"<p>{_file(code, f['p'])}</p>" for f in fs[:40]) + (f"<p>and {len(fs) - 40} more</p>" if len(fs) > 40 else "") + "</details>")
    if code.data.get("other"):
        out.append(f'<details><summary>Other files, only counted <span>{sum(n for _, n in code.data["other"]):,}</span></summary><p>{e(", ".join(f"{n} {k}" for k, n in code.data["other"]))}</p></details>')
    if skipped := code.data.get("not_copied", 0) + len(code.data.get("clash", [])):
        out.append(f"<p>{skipped:,} files were unavailable for citation because of the size limit or a file path conflict.</p>")
    if failed := code.data.get("failed"):
        out.append(f"<p>The parser reported errors in {len(failed):,} files. Some calls may be missing.</p>")
    if unparsed := code.data.get("not_parsed"):
        out.append(f"<p>The call map excludes files in these languages. {e(', '.join(unparsed))}.</p>")
    left = code.data["docs_left"]
    if left:
        out.append(f'<details><summary>Documents outside the initial reading copy <span>{len(left)}</span></summary>' + "".join(f"<p>{_file(code, p)} <span>{n:,} words, {e(w)}</span></p>" for p, n, w in left[:60]) + "</details>")
    return "".join(out)


def _file(code: Code, p: str) -> str:
    u = code.link(p)
    return f'<a href="{e(u)}">{e(p)}</a>' if u else f"<code>{e(p)}</code>"


def _at(code: Code, at: str) -> str:
    p, _, n = at.rpartition(":")
    u = code.link(p, int(n))
    return f'<a href="{e(u)}">{e(at)}</a>' if u else e(at)


def _vendor(code: Code, x: dict) -> str:
    u = code.link(x["root"]).replace("/blob/", "/tree/")
    name = f'<code>{e(x["root"])}</code>' + (f" ({e(x['name'])})" if x["name"] not in x["root"] else "")
    return f'<a href="{e(u)}">{name}</a>' if u else name


def head(code: Code, brief: list[dict], words: int, minutes: str, docs: int, trust: str, fresh: str) -> str:
    d = code.data
    src = [f for f in d["files"] if f["k"] == "source"]
    lines = sum(f["n"] - f["t"] for f in src)
    kinds = Counter(b["how"] for b in brief if b.get("how"))
    total = sum(kinds.values())
    name = d["remote"] or d["name"]
    u = re.sub(r"/(?:-/)?blob/.*$|/src/commit/.*$", "", d["base"])
    who = f'<a href="{e(u)}">{e(name)}</a>' if u else e(name)
    at = f" at commit <a href=\"{e(u)}/tree/{e(d['commit'])}\"><code>{e(d['commit'][:10])}</code></a>" if d["commit"] and u else f" at commit <code>{e(d['commit'][:10])}</code>" if d["commit"] else ""
    arrows = ""
    if total:
        arrows = f" Of {total} {'arrows' if total != 1 else 'arrow'}, the syntax resolves {kinds['proved']}."
        if n := kinds["name"]:
            arrows += f" {n} {'matches' if n == 1 else 'match'} by name only."
        if n := kinds["inferred"]:
            arrows += f" {n} {'is' if n == 1 else 'are'} inferred."
        arrows += " Static checks cannot confirm runtime behavior."
    return (
        f"<p>{words:,} words · About {minutes} in full. Select a statement to see its sources.</p>"
        f"<details class=\"evidence\"><summary>Sources and checks</summary>"
        f"<p>{who}{at}. {lines:,} lines of source in {len(src):,} files and {docs} documents. {fresh}</p>"
        f"<p>Each cited line exists.{arrows} {trust}</p></details>"
    )


def slugs(sections: list[dict], names: list[str]) -> dict[str, str]:
    """Where a box of the picture leads: the heading of its part."""
    out = {}
    for x in sections:
        for k, t in [(x["id"], x["title"]), *x["topics"]]:
            for n in names:
                if re.sub(r"[*`]", "", t).strip().lower() == n.lower():
                    out.setdefault(n, k)
    return out


def outline_of(d: Path) -> dict:
    return outline(d)
