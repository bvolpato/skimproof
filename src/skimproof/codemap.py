"""The map of a repository: what is central, where it starts, and what calls what. Scripts make it, so that an agent reads the right code first."""

from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from functools import cached_property, lru_cache
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from .about import about, names
from .about import folders as says
from .repo import MANIFEST, SUBMODULE, SUPPORT, File, Repo, documents, entries, safe, surfaces
from .syntax import PARSED, PROVED, Index

CORE = 40  # files in the map with their functions
COPY = 120_000_000  # bytes of source that a bundle holds


def pagerank(nodes: list[str], edges: Counter, rounds: int = 50) -> dict[str, float]:
    if not nodes:
        return {}
    out: Counter = Counter()
    for (a, _), w in edges.items():
        out[a] += w
    n = len(nodes)
    r = dict.fromkeys(nodes, 1 / n)
    for _ in range(rounds):
        rest = 0.15 / n + 0.85 * sum(r[x] for x in nodes if not out[x]) / n
        new = dict.fromkeys(nodes, rest)
        for (a, b), w in edges.items():
            new[b] += 0.85 * r[a] * w / out[a]
        r = new
    return r


def cite(p: str) -> str:
    """A path as a citation writes it. A space, a comma, or a bracket would end it."""
    return re.sub(r"[\s\[\],`%]", lambda m: f"%{ord(m[0]):02X}", p)


class Ranks:
    """Four orders of the source files, and one that joins them. Each alone misleads: callees are utilities, changes follow the current work, and size follows style."""

    def __init__(self, r: Repo, x: Index) -> None:
        self.files = [f.path for f in r.of("source")]
        mine = set(self.files)
        links: Counter = Counter()
        self.into: dict[int, int] = Counter()
        self.outof: dict[int, int] = Counter()
        self.links: dict[tuple[str, str], list] = defaultdict(list)
        for c in x.calls:
            if c.how != PROVED:
                continue
            to = x.defs[c.to]
            self.into[c.to] += 1
            if c.caller >= 0:
                self.outof[c.caller] += 1
            if to.path != c.path and c.path in mine and to.path in mine:
                links[c.path, to.path] += 1
                self.links[c.path, to.path].append(c)
        self.edges = Counter({k: math.sqrt(v) for k, v in links.items()})
        self.foundation = pagerank(self.files, self.edges)
        self.conductor = pagerank(self.files, Counter({(b, a): w for (a, b), w in self.edges.items()}))
        self.hot = {p: r.churn[p] for p in self.files}
        self.size = {f.path: f.lines - x.test_lines[f.path] for f in r.of("source")}
        score: dict[str, float] = dict.fromkeys(self.files, 0.0)
        for ranks, weight in ((self.conductor, 1.3), (self.foundation, 1.0), (self.hot, 0.8), (self.size, 0.7)):
            for i, p in enumerate(sorted(self.files, key=lambda p: -ranks.get(p, 0))):
                score[p] += weight / (10 + i)
        for p in self.files:
            # Scripts and build files support a project, and they are seldom its core.
            if SUPPORT.search(p) or not self.edges and len(self.files) > 30:
                score[p] *= 0.55
        self.score = score

    @property
    def order(self) -> list[str]:
        return sorted(self.score, key=lambda p: -self.score[p])

    def roles(self, p: str) -> list[str]:
        n = max(5, min(15, len(self.files) // 6))
        out = []
        for name, ranks in (("conductor", self.conductor), ("foundation", self.foundation), ("hot spot", self.hot)):
            top = sorted(self.files, key=lambda q: -ranks.get(q, 0))[:n]
            if p in top and ranks.get(p, 0) > 0:
                out.append(name)
        return out


def save(d: Path, r: Repo, x: Index, snippets: bool = True) -> list[File]:
    """Write the code that can be cited, its index, and the map. Vendored and generated files are only listed."""
    ranks = Ranks(r, x)
    take, left = documents(r, ranks.order)
    total = copied = 0
    taken: set[str] = set()
    clash: list[str] = []
    home = d / "code"
    order = {p: i for i, p in enumerate(ranks.order)}
    read = {f.path for f in take}
    first = {"source": 2, "example": 3, "doc": 4, "config": 5, "test": 6}
    for f in sorted(r.files, key=lambda f: (f.path not in read, 1 if f.kind == "config" and (PurePosixPath(f.path).name in MANIFEST or re.match(r"\.github/workflows/|\.gitlab-ci|\.circleci/|azure-pipelines|Jenkinsfile", f.path)) else first.get(f.kind, 9), order.get(f.path, 10**6))):
        keep = f.kind in ("source", "test", "example", "doc") or (f.kind == "config" and f.size < 120_000)
        if not keep or not f.data or total + len(f.data) > COPY or not safe(f.path):
            continue
        # A disk can treat Store.py and store.py as one file, and a folder can have the name of a file.
        low = f.path.lower()
        if low in taken or any(str(q).lower() in taken for q in PurePosixPath(low).parents):
            clash.append(f.path)
            continue
        p = home / f.path
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(f.data)
        except OSError:
            clash.append(f.path)
            continue
        taken.add(low)
        total += len(f.data)
        copied += f.kind == "source"
    data = {
        "name": r.name, "commit": r.commit, "base": r.base, "tree": r.tree, "remote": r.remote, "dirty": r.dirty, "snippets": snippets,
        "files": [{"p": f.path, "k": f.kind, "l": f.lang, "n": f.lines, "t": x.test_lines[f.path]} for f in r.files if f.kind in ("source", "test", "example", "config", "generated")],
        "vendored": [{"root": v.root, "name": v.name, "version": v.version, "license": v.license, "files": v.files, "lines": v.lines, "lang": v.langs.most_common(1)[0][0] if v.langs else "", "used": v.used, "uses": v.uses} for v in r.vendored],
        "entries": entries(r, ranks.conductor), "surfaces": surfaces(r), "docs_left": [[f.path, len(f.data.split()), why] for f, why in left],
        "defs": [[y.path, y.name, y.owner, y.kind, y.start, y.end, int(y.test), y.sign, y.doc] for y in x.defs],
        "edges": [[c.caller, c.path, c.line, c.to, c.how] for c in x.calls if c.how],
        "core": ranks.order[:CORE], "not_copied": sum(bool(f.data) for f in r.of("source")) - copied - sum(f.path in clash for f in r.of("source")), "clash": clash,
        "other": Counter(PurePosixPath(f.path).suffix.lower() or PurePosixPath(f.path).name for f in r.files if f.kind == "other").most_common(14), "not_parsed": sorted({f.lang for f in r.of("source") if f.lang not in PARSED}), "failed": x.failed,
    }
    said = {f.path: about(f) for f in r.of("source")}
    per: dict[str, list] = defaultdict(list)
    for y in x.defs:
        per[y.path].append(y)
    place = {p: i for i, p in enumerate(ranks.order)}
    (d / "files.txt").write_text("".join(f"{cite(f.path)} ({f.lines - x.test_lines[f.path]:,} lines{', rank ' + str(place[f.path] + 1) if place.get(f.path, 999) < 200 else ''}): {said[f.path] or names(per[f.path]) or 'no functions'}\n" for f in sorted(r.of("source"), key=lambda f: f.path)), encoding="utf-8")
    (d / "trees.txt").write_text(trees(x), encoding="utf-8")
    (d / "code.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (d / "map.md").write_text(text(r, x, ranks, data, take, said), encoding="utf-8")
    (d / "symbols.txt").write_text("".join(f"{cite(y.path)}:{y.start}-{y.end} {y.kind} {y.label}{'  # ' + y.doc if y.doc else ''}\n" for y in x.defs if not y.test), encoding="utf-8")
    (d / "calls.txt").write_text("".join(f"{cite(c.path)}:{c.line} {x.defs[c.caller].label if c.caller >= 0 else '(file)'} -> {x.defs[c.to].label} {cite(x.defs[c.to].path)}:{x.defs[c.to].start} {c.how}\n" for c in x.calls if c.how), encoding="utf-8")
    return take


def trees(x: Index, most: int = 12_000) -> str:
    """For each function that leads many others: what it calls, and what those call, so that a flow can be followed without opening the code."""
    out: dict[int, dict[int, tuple[int, str]]] = defaultdict(dict)
    into: Counter = Counter()
    for c in x.calls:
        if c.how and c.caller >= 0 and c.to != c.caller and not x.defs[c.caller].test:
            out[c.caller].setdefault(c.to, (c.line, c.how))
            into[c.to] += 1

    def weight(i: int) -> float:
        y = x.defs[i]
        return len(out.get(i, ())) + 2 * sum(x.defs[t].path != y.path for t in out.get(i, ()))

    def row(i: int, deep: int, seen: set[int], rows: list[str]) -> None:
        kids = [(t, n, how) for t, (n, how) in out.get(i, {}).items() if t not in seen and not (into[t] > 30 and weight(t) < 4)]
        kids = sorted(sorted(kids, key=lambda k: -weight(k[0]) - (3 if x.defs[k[0]].path != x.defs[i].path else 0))[: 14 if deep == 1 else 4], key=lambda k: k[1])
        for t, n, how in kids:
            y = x.defs[t]
            seen.add(t)
            rows.append(f"{'  ' * deep}{n} {'~' if how != PROVED else ''}{y.label} {cite(y.path)}:{y.start}")
            if deep < 2 and len(rows) < 26:
                row(t, deep + 1, seen, rows)

    parts = []
    for i in sorted((i for i in out if not x.defs[i].test and len(out[i]) > 1), key=lambda i: -weight(i))[:most]:
        y, rows = x.defs[i], []
        row(i, 1, {i}, rows)
        parts.append((y.path, y.start, f"## {y.label} {cite(y.path)}:{y.start}-{y.end}" + (f"  # {y.doc}" if y.doc else "") + "\n" + "\n".join(rows)))
    return "A number is the line of the call. ~ only fits by name.\n\n" + "\n\n".join(t for _, _, t in sorted(parts)) + "\n"


def _folders(size: dict[str, int], rows: int = 30) -> dict[str, tuple[int, int]]:
    """Folder: files and lines. The largest is split first, so that each row says something."""
    out: dict[str, list[str]] = {".": list(size)}
    done: set[str] = set()
    while len(out) < rows:
        big = max((k for k in out if k not in done), key=lambda k: sum(size[p] for p in out[k]), default=None)
        if big is None:
            break
        done.add(big)
        depth = 0 if big == "." else big.count("/") + 1
        parts: dict[str, list[str]] = {}
        for p in out[big]:
            q = p.split("/")
            parts.setdefault("/".join(q[: depth + 1]) if len(q) > depth + 1 else big, []).append(p)
        whole = sum(size.values())
        if set(parts) == {big} or (depth and sum(size[p] for p in out[big]) * 25 < whole):
            continue
        for k in [k for k in parts if k != big and len(parts) > 12 and sum(size[p] for p in parts[k]) * 100 < whole]:
            rest = "other small folders" if big == "." else f"{big}, other folders"
            parts.setdefault(rest, []).extend(parts.pop(k))
            done.add(rest)
        if len(out) + len(parts) - 1 > rows * 1.5:
            continue
        del out[big]
        out.update(parts)
    return {k: (len(v), sum(size[p] for p in v)) for k, v in out.items()}


def text(r: Repo, x: Index, ranks: Ranks, data: dict, take: list, said: dict[str, str]) -> str:
    """About 10,000 tokens. The order is what a reader needs first."""
    size = {f.path: f.lines for f in r.files}
    by_kind: dict[str, list[int]] = {}
    for f in r.files:
        row = by_kind.setdefault(f.kind, [0, 0])
        row[0] += 1
        row[1] += f.lines
    inline = sum(x.test_lines[f.path] for f in r.of("source"))
    langs = Counter()
    for f in r.of("source"):
        langs[f.lang] += f.lines
    out = [f"# Map of {r.name}" + (f" at commit {r.commit[:10]}" if r.commit else ""), "",
           "A script made this from syntax trees. No code ran. A call is listed only if an import, a path, or a known type proves its target. Calls that only fit by name, and calls through traits, interfaces, queues, HTTP, or macros, are not here: find those in the code.", ""]
    out += ["## Size", "", "| Kind | Files | Lines |", "| --- | --- | --- |", *(f"| {k} | {n:,} | {m:,} |" for k, (n, m) in sorted(by_kind.items(), key=lambda kv: -kv[1][1]))]
    out += ["", "Source by language: " + ", ".join(f"{k} {n:,}" for k, n in langs.most_common(8)) + f" lines. Tests inside source files: {inline:,} lines." + (f" Not parsed, so no calls: {', '.join(data['not_parsed'])}." if data["not_parsed"] else ""), ""]

    out += ["## Where it starts", ""]
    shown, scripts, support = [], 0, 0
    for e in data["entries"]:
        scripts += e["kind"] == "script"
        support += bool(SUPPORT.search(e["at"]))
        if not (e["kind"] == "script" and scripts > 8) and not (SUPPORT.search(e["at"]) and support > 8) and (len(shown) < 28 or e["kind"] == "script"):
            shown.append(e)
    out += [f"- {e['kind']} `{e['name']}`: {e['at']}" + (f" -> {e['target']}" if e["target"] else "") for e in shown]
    more = len(data["entries"]) - len(shown)
    out += [f"- {more} more scripts and entry points"] * (more > 0) + [""]

    folders = _folders({f.path: f.lines - x.test_lines[f.path] for f in r.of("source")})
    speaks = says(r, said)
    out += ["## Folders of source", "", "files.txt says the same for each file.", "", "| Folder | Files | Lines without tests | It says |", "| --- | --- | --- | --- |", *(f"| {k} | {n:,} | {m:,} | {speaks.get(k, '').replace('|', '/')} |" for k, (n, m) in sorted(folders.items(), key=lambda kv: -kv[1][1])[:30]), ""]

    out += ["## Core files", "", "Conductors call many parts. Foundations are called by many parts. Hot spots change often. \"in\" counts proved calls to a function, \"out\" counts proved calls from it.", ""]
    near: dict[str, Counter] = defaultdict(Counter)
    back: dict[str, Counter] = defaultdict(Counter)
    for (a, b), cs in ranks.links.items():
        near[a][b] = len(cs)
        back[b][a] = len(cs)
    per: dict[str, list] = defaultdict(list)
    for y in x.defs:
        if not y.test:
            per[y.path].append(y)
    for i, p in enumerate(ranks.order[:CORE]):
        n = 7 if i < 14 else 4 if i < 26 else 2
        roles = ranks.roles(p)
        out.append(f"### {cite(p)} ({size[p] - x.test_lines[p]:,} lines{', ' + format(x.test_lines[p], ',') + ' more of tests' if x.test_lines[p] else ''}){' ' + ', '.join(roles) if roles else ''}")
        if said.get(p):
            out.append(said[p])
        if back[p]:
            out.append("called from: " + ", ".join(f"{q} {k}" for q, k in back[p].most_common(5)))
        if near[p]:
            out.append("calls: " + ", ".join(f"{q} {k}" for q, k in near[p].most_common(5)))
        best = sorted((y for y in per[p] if y.kind != "const"), key=lambda y: -(math.sqrt(ranks.into[y.id]) + 1.2 * math.sqrt(ranks.outof[y.id]) + (1.5 if y.kind == "class" and ranks.into[y.id] else 0)))
        for y in sorted(best[:n], key=lambda y: y.start):
            out.append(f"- {y.start}-{y.end} {y.kind} `{y.label}` in {ranks.into[y.id]} out {ranks.outof[y.id]}" + (f": {y.doc[:90]}" if y.doc else ""))
        out.append("")

    out += ["## Strongest links between files", ""]
    for (a, b), cs in sorted(ranks.links.items(), key=lambda kv: -len(kv[1]))[:26]:
        c = cs[0]
        out.append(f"- {a} -> {b}: {len(cs)} calls, for example {c.path}:{c.line} `{x.defs[c.caller].label if c.caller >= 0 else '(file)'}` -> `{x.defs[c.to].label}` {b}:{x.defs[c.to].start}")
    out.append("")

    place: dict[str, list] = defaultdict(list)
    for y in x.defs:
        if y.kind in ("class", "interface") and not y.test and y.path in size:
            place[y.name].append(y)
    methods: Counter = Counter()
    for y in x.defs:
        if y.owner and not y.test and ranks.into[y.id] and y.owner in place:  # several types can have one name
            home = PurePosixPath(y.path).parent
            mine = [t for t in place[y.owner] if t.path == y.path] or [t for t in place[y.owner] if PurePosixPath(t.path).parent == home] or place[y.owner]
            if len({t.path for t in mine}) == 1:
                methods[mine[0].id] += ranks.into[y.id]
    out += ["## Main types, by proved calls to their methods", ""]
    out += [f"- `{y.name}` {y.path}:{y.start} ({n} calls)" + (f": {y.doc[:90]}" if y.doc else "") for y, n in ((x.defs[i], n) for i, n in methods.most_common(24) if n > 1)] + [""]

    if data["surfaces"]:
        out += ["## Names that users and other systems see", ""]
        for k, rows in data["surfaces"].items():
            own = [v for v in rows if v[1].split(":")[0] in size]
            own.sort(key=lambda v: -ranks.score.get(v[1].rsplit(":", 1)[0], 0))
            out.append(f"- {k}: " + ", ".join(f"`{a}` {b}" for a, b in own[:14]) + (f", and {len(own) - 14} more" if len(own) > 14 else ""))
        out.append("")
    conf = [f.path for f in r.of("config") if PurePosixPath(f.path).name in ("Cargo.toml", "package.json", "pyproject.toml", "go.mod", "Makefile", "justfile", "Dockerfile", "docker-compose.yml", "compose.yaml") or f.path.startswith(".github/workflows/") or PurePosixPath(f.path).name.startswith(("Dockerfile", ".gitlab-ci"))]
    out += ["## Build, run, and release files", "", ", ".join(sorted(conf, key=lambda p: (p.count("/"), p))[:40]) or "none", ""]
    out += ["## Documents", "", "Read these in read.md: " + (", ".join(f"{f.path} ({len(f.data.split()):,} words" + (f" of {f.cut:,}, the start of each section" if f.cut else "") + ")" for f in take) or "none"), ""]
    if data["docs_left"]:
        why: dict[str, list[str]] = {}
        for p, n, w in data["docs_left"]:
            why.setdefault(w, []).append(f"{p} ({n:,})")
        out += ["Not read:", *(f"- {w}: {', '.join(v[:8])}{f', and {len(v) - 8} more' if len(v) > 8 else ''}" for w, v in why.items()), ""]
    if data["vendored"]:
        out += ["## Vendored code, only to mention", "", "Copied from other projects and not read. \"imported by\" counts files of this repository.", "",
                *(f"- {v['root']}: {v['version']}" if v["version"] == SUBMODULE else f"- {v['root']}: {v['name']} {v['version']}, {v['files']:,} files, {v['lines']:,} lines of {v['lang'] or 'other files'}, " + (f"imported by {v['used']} file{'s' * (v['used'] != 1)}" if v["used"] else "no import found") + (f", see {', '.join(v['uses'][:2])}" if v["uses"] else "") for v in data["vendored"][:20]),
                *([f"- {len(data['vendored']) - 20} more packages"] if len(data["vendored"]) > 20 else []), ""]
    ex = [f for f in data["files"] if f["k"] == "example"]
    if ex:
        out += ["## Examples, not in a part unless you put them there", "", ", ".join(f["p"] for f in ex[:14]) + (f", and {len(ex) - 14} more" if len(ex) > 14 else ""), ""]
    if data["other"]:
        out += ["## Other files, only counted", "", ", ".join(f"{n} {k}" for k, n in data["other"]), ""]
    gen = [f for f in data["files"] if f["k"] == "generated"]
    if gen:
        out += ["## Generated code, not read", "", ", ".join(f["p"] for f in gen[:12]) + (f", and {len(gen) - 12} more" if len(gen) > 12 else ""), ""]
    return "\n".join(out)


# ---------------------------------------------------------------- what the checks and the page ask


class Code:
    """The code of a bundle: lines, definitions, and calls."""

    def __init__(self, d: Path) -> None:
        self.d = d
        self.data = json.loads((d / "code.json").read_text(encoding="utf-8"))
        self._lines: dict[str, list[str]] = {}

    @cached_property
    def files(self) -> dict[str, dict]:
        return {f["p"]: f for f in self.data["files"]}

    @cached_property
    def paths(self) -> set[str]:
        root = self.d / "code"
        return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}

    def find(self, path: str) -> str:
        """A path in the bundle, or the only one that ends with it."""
        if path not in self.paths:
            path = unquote(path)
        if path in self.paths:
            return path
        near = [p for p in self.paths if p.endswith("/" + path)]
        return near[0] if len(near) == 1 else ""

    def lines(self, path: str) -> list[str]:
        if path not in self._lines:
            self._lines[path] = (self.d / "code" / path).read_text(encoding="utf-8", errors="replace").split("\n") if path in self.paths else []
        return self._lines[path]

    def text(self, path: str, a: int, b: int) -> str:
        return "\n".join(self.lines(path)[a - 1 : b])

    @cached_property
    def defs(self) -> list[dict]:
        keys = ("path", "name", "owner", "kind", "start", "end", "test", "sign", "doc")
        return [dict(zip(keys, row, strict=True), id=i) for i, row in enumerate(self.data["defs"])]

    @cached_property
    def by_path(self) -> dict[str, list[dict]]:
        out: dict[str, list[dict]] = defaultdict(list)
        for y in self.defs:
            out[y["path"]].append(y)
        return out

    @cached_property
    def by_name(self) -> dict[str, list[dict]]:
        out: dict[str, list[dict]] = defaultdict(list)
        for y in self.defs:
            out[y["name"]].append(y)
        return out

    @cached_property
    def calls_at(self) -> dict[tuple[str, int], list[list]]:
        out: dict[tuple[str, int], list[list]] = defaultdict(list)
        for e in self.data["edges"]:
            out[e[1], e[2]].append(e)
        return out

    def around(self, path: str, line: int) -> list[dict]:
        """The definitions that hold a line, the innermost first."""
        return sorted((y for y in self.by_path.get(path, []) if y["start"] <= line <= y["end"]), key=lambda y: y["end"] - y["start"])

    def link(self, path: str, a: int = 0, b: int = 0) -> str:
        if not self.data["base"]:
            return ""
        from urllib.parse import quote

        a = 0 if path.endswith(".ipynb") else a  # the lines of a notebook are not the lines of its file
        return self.data["base"] + quote(self.data["tree"] + path) + (f"#L{a}" + (f"-L{b}" if b > a else "") if a else "")

    @cached_property
    def words(self) -> set[str]:
        """Every identifier of the repository, to tell a wrong name from one that is only not cited."""
        out: set[str] = set()
        for p in self.paths:
            out.update(re.findall(r"[A-Za-z_][\w-]*", "\n".join(self.lines(p))))
            out.update(x for x in re.split(r"[/.]", p))
        return out


@lru_cache(maxsize=3)
def _open(path: str, stamp: int) -> Code:
    return Code(Path(path))


def open_code(d: Path) -> Code:
    """One object for the several steps of a build."""
    return _open(str(d.absolute()), (d / "code.json").stat().st_mtime_ns)


def is_repo(d: Path) -> bool:
    return (d / "code.json").exists()
