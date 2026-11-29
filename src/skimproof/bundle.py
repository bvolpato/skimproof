"""A bundle is a directory: source.json, source.md, and figures/ with native files."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import unquote

from .text import FIGURE_URL, Block, norm, split_sentences

SCHEMA = 1


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load(d: Path) -> dict:
    return json.loads((d / "source.json").read_text(encoding="utf-8"))


def save(d: Path, src: dict) -> None:
    (d / "source.json").write_text(json.dumps(src, indent=1, ensure_ascii=False), encoding="utf-8")
    (d / "source.md").write_text(to_agent_markdown(src), encoding="utf-8")
    (d / "read.md").write_text(to_read(src), encoding="utf-8")
    # One reading copy for each document, so that several readers can share the work.
    for x in src["meta"].get("docs", []):
        (d / x["id"]).mkdir(exist_ok=True)
        (d / x["id"] / "source.md").write_text(to_agent_markdown(src, {x["id"]}), encoding="utf-8")


def only(src: dict, docs: set[str]) -> dict:
    """The part of a set that belongs to these documents, with the same IDs."""
    return {"meta": {**src["meta"], "docs": [x for x in src["meta"].get("docs", []) if x["id"] in docs]},
            "sentences": [s for s in src["sentences"] if s.get("doc") in docs], "figures": [f for f in src["figures"] if f.get("doc") in docs]}


def load_ledger(d: Path, part: str = "") -> dict:
    """ledger.json plus the parts in ledger.d. Several readers can each write one part."""
    if part:
        return _settle(json.loads((d / "ledger.d" / f"{part}.json").read_text(encoding="utf-8")))
    L = json.loads((d / "ledger.json").read_text(encoding="utf-8")) if (d / "ledger.json").exists() else {}
    own = {a["s"] for u in L.get("units", []) for a in u.get("anchors", []) if a.get("s")}
    for p in sorted((d / "ledger.d").glob("*.json")):
        x = json.loads(p.read_text(encoding="utf-8"))
        # A unit of the whole brief takes back a sentence that a part wrote off.
        for w in x.get("writeoffs", []):
            if own & set(expand(w.get("ids", []))):
                w["ids"] = [s for s in expand(w["ids"]) if s not in own]
        for k in ("units", "writeoffs", "figures", "conflicts"):
            L[k] = [*L.get(k, []), *x.get(k, [])]
    L.setdefault("units", [])
    # The writer of the whole brief has the last word on what a part called a must, and on which figures to show.
    for k, field, rows in (("tiers", "tier", L["units"]), ("figure_use", "use", L.get("figures", []))):
        for x in rows:
            if x.get("id") in L.get("override", {}).get(k, {}):
                x[field] = L["override"][k][x["id"]]
    return _settle(L)


def expand(ids: list[str] | str) -> list[str]:
    out: list[str] = []
    for part in [ids] if isinstance(ids, str) else ids:
        m = re.fullmatch(r"(s)(\d+)-s?(\d+)", part)
        out += [f"s{n:0{len(m[2])}d}" for n in range(int(m[2]), int(m[3]) + 1)] if m else [part]
    return out


def _settle(L: dict) -> dict:
    """A write-off with rest covers the sentences of its range that no unit and no other write-off uses."""
    taken = {a["s"] for u in L.get("units", []) for a in u.get("anchors", []) if a.get("s")}
    taken |= {s for w in L.get("writeoffs", []) if not w.get("rest") for s in expand(w.get("ids", []))}
    for w in L.get("writeoffs", []):
        if w.get("rest"):
            w["ids"] = [s for s in expand(w.get("ids", [])) if s not in taken]
            w["rest"] = False
            taken |= set(w["ids"])
    return L


def load_blind(d: Path) -> dict:
    out: dict = {}
    for p in [d / "blind.json", *sorted((d / "blind.d").glob("*.json"))]:
        if p.exists():
            out.update(json.loads(p.read_text(encoding="utf-8")))
    return out


def build(meta: dict, blocks: list[Block], figures: list[dict]) -> dict:
    """Assign sentence IDs, drop exact duplicate blocks, and place figures."""
    by_id = {f["id"]: f for f in figures}
    sentences: list[dict] = []
    heading: list[str] = []
    seen: set[str] = set()
    dropped = 0
    sid = 0
    for bi, b in enumerate(blocks):
        key = norm(b.text).lower()
        long_enough = len(key.split()) >= 8
        # A caption that only repeats a captured figure caption stays attached to the figure.
        if long_enough and key in seen and b.kind != "code":
            dropped += 1
        elif b.kind == "heading":
            heading = heading[: max(b.level - 1, 0)] + [b.text]
            sid += 1
            sentences.append({"id": f"s{sid:04d}", "kind": "heading", "block": bi, "level": b.level, "text": b.text})
        elif b.text:
            seen.add(key)
            parts = [b.text] if b.kind in ("code", "row", "nav") else split_sentences(b.text)
            for p in parts:
                sid += 1
                s = {"id": f"s{sid:04d}", "kind": b.kind, "block": bi, "text": p, "under": heading[-1] if heading else ""}
                if b.lang:
                    s["lang"] = b.lang
                if b.page:
                    s["page"] = b.page
                sentences.append(s)
        for ref in b.figures:
            src = ref.split("\x00")[0]
            if src.startswith(FIGURE_URL):
                fid = src[len(FIGURE_URL) :].strip("/")
                if fid in by_id and "after" not in by_id[fid]:
                    by_id[fid]["after"] = sentences[-1]["id"] if sentences else ""
    for f in figures:
        if "after" not in f:
            f["after"] = ""
            f.setdefault("flags", []).append("unplaced")
    meta = {**meta, "schema": SCHEMA, "captured": dt.datetime.now(dt.UTC).isoformat(timespec="seconds")}
    meta["words"] = sum(len(s["text"].split()) for s in sentences if s["kind"] in ("para", "item", "quote", "row"))
    meta["duplicate_blocks_dropped"] = dropped
    return {"meta": meta, "sentences": sentences, "figures": figures}


def doc_name(target: str, src: dict) -> str:
    """A short name for a document: its title if a fetch tool saved it with one, its file name, or the title of a page that has none."""
    if src["meta"].get("named") and src["meta"].get("title"):
        return src["meta"]["title"]
    last = unquote(re.sub(r"[?#].*$", "", target).rstrip("/").rsplit("/", 1)[-1])
    return last if re.search(r"\.\w{1,5}$", last) or len(last) > 3 else (src["meta"].get("title") or target)[:40]


def merge(parts: list[tuple[str, str, dict]]) -> dict:
    """Put several captured documents in one bundle. IDs are unique, and each sentence and figure keeps its document."""
    sentences: list[dict] = []
    figures: list[dict] = []
    docs: list[dict] = []
    names: dict[str, int] = {}
    empty: list[str] = []
    block = 0
    for sub, target, src in parts:
        name = doc_name(target, src)
        if not src["figures"] and not any(s["kind"] != "heading" for s in src["sentences"]):
            empty.append(name)
            continue
        names[name] = names.get(name, 0) + 1
        if names[name] > 1:
            name = f"{name} ({names[name]})"
        new: dict[str, str] = {}
        for s in src["sentences"]:
            new[s["id"]] = f"s{len(sentences) + 1:04d}"
            sentences.append({**s, "id": new[s["id"]], "block": s["block"] + block, "doc": sub})
        block = max((s["block"] for s in sentences), default=0) + 1
        first = new.get(src["sentences"][0]["id"], "") if src["sentences"] else ""
        for f in src["figures"]:
            g = {**f, "id": f"f{len(figures) + 1:02d}", "doc": sub, "after": new.get(f["after"], first)}
            for k in ("view",):
                if g.get(k):
                    g[k] = f"{sub}/{g[k]}"
            if g.get("frames"):
                g["frames"] = [f"{sub}/{x}" for x in g["frames"]]
            if (g.get("native") or {}).get("path"):
                g["native"] = {**g["native"], "path": f"{sub}/{g['native']['path']}"}
            g["links"] = [{**x, "s": new[x["s"]]} for x in f.get("links", []) if x["s"] in new]
            figures.append(g)
        m = src["meta"]
        docs.append({"id": sub, "name": name, "title": m.get("title", ""), "url": m.get("url", ""), "path": m.get("path", ""), "words": m["words"], "kind": m["kind"], "extractor": m.get("extractor", ""), "figures": len(src["figures"]),
                     "group": m.get("group", ""), "updated": m.get("updated", ""), "skipped_visuals": m.get("skipped_visuals", {}), "unread_pages": m.get("unread_pages", 0)})
    first_meta = parts[0][2]["meta"]
    meta = {"title": f"{len(docs)} documents", "url": "", "path": "", "lang": first_meta.get("lang", ""), "kind": "set", "docs": docs, "words": sum(x["words"] for x in docs), "ocr": first_meta.get("ocr", []),
            "schema": SCHEMA, "captured": first_meta["captured"], "empty": empty, "extractor": "", "duplicate_blocks_dropped": sum(p[2]["meta"]["duplicate_blocks_dropped"] for p in parts)}
    return {"meta": meta, "sentences": sentences, "figures": figures}


CODE_LINES = 16


def to_read(src: dict, ids: set[str] | None = None) -> str:
    """The short reading copy: one number for each sentence, one line for each paragraph, one header for each table, one line for each figure."""
    m = src["meta"]
    docs = {x["id"]: x for x in m.get("docs", [])}
    here = [s for s in src["sentences"] if ids is None or s["id"] in ids]
    shown = {s["id"] for s in here}
    in_docs = {s.get("doc") for s in here}
    after: dict[str, list[dict]] = {}
    for f in src["figures"]:
        after.setdefault(f["after"] if f["after"] in shown else "", []).append(f)
    out = [f"# {m.get('title') or 'Source'}" if not docs else f"# {len([x for x in docs if x in in_docs])} documents", m.get("url") or m.get("path") or "", ""]

    def figure(f: dict) -> None:
        if docs and f.get("doc") not in in_docs:
            return
        t = figure_text(f)
        said = " ".join(dict.fromkeys(t[k] for k in ("caption", "alt", "label") if t.get(k)))
        inside = " ".join((t.get("svg") or next((v for k, v in t.items() if k.startswith("ocr")), "")).split()[:40])
        out.append(f"![{f['id']}]({f.get('view') or (f.get('native') or {}).get('path', '')}) {said[:200]}" + (f" | text: {inside}" if inside else ""))

    for f in after.get("", []) if ids is None else []:
        figure(f)
    doc = block = None
    cols: list[str] = []
    for i, s in enumerate(here):
        n = int(s["id"][1:])
        if docs and s.get("doc") != doc:
            doc = s.get("doc")
            x = docs[doc]
            out += ["", f"# {doc} {x['name']}" + (f" (changed {x['updated']})" if x.get("updated") else ""), ""]
        if s["kind"] == "heading":
            cols = []
            out += ["", "#" * max(2, s["level"]) + f" {s['text']}", ""]
        elif s["kind"] == "nav":
            out.append("(a list of contents or an index, left out)")
        elif s["kind"] == "code":
            lines = s["text"].splitlines()
            more = f"\n(+{len(lines) - CODE_LINES} lines in source.md)" if len(lines) > CODE_LINES else ""
            out.append(f"[{n}] ```{s.get('lang', '')}\n" + "\n".join(lines[:CODE_LINES]) + more + "\n```")
        elif s["kind"] == "row":
            cells = [c.split(": ", 1) for c in s["text"].split(" | ")]
            heads = [c[0] for c in cells if len(c) == 2]
            if len(heads) == len(cells) and all(len(h) < 60 for h in heads):
                if heads != cols:
                    cols = heads
                    out.append("| " + " | ".join(heads) + " |")
                out.append(f"[{n}] " + " | ".join(c[1] for c in cells))
            else:
                out.append(f"[{n}] {s['text']}")
        else:
            cols = []
            lead = {"item": "- ", "quote": "> "}.get(s["kind"], "")
            if s["block"] == block and i and here[i - 1]["kind"] == s["kind"]:
                out[-1] += f" [{n}] {s['text']}"
            else:
                out.append(f"{lead}[{n}] {s['text']}")
        block = s["block"]
        for f in after.get(s["id"], []):
            figure(f)
            block = None
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)) + "\n"


def tokens(text: str) -> int:
    """A rough count, to plan the reading."""
    return len(text) // 4


def figure_text(f: dict) -> dict[str, str]:
    """Every text layer of a figure, by provenance. These are the layers that anchors can quote."""
    layers = f.get("layers", {})
    out = {k: layers[k] for k in ("alt", "label", "title", "caption", "near", "svg") if layers.get(k)}
    for engine, lines in (layers.get("ocr") or {}).items():
        out[f"ocr:{engine}"] = "\n".join(x["text"] for x in lines)
    return {k: (v if isinstance(v, str) else "\n".join(v)) for k, v in out.items()}


def to_agent_markdown(src: dict, docs_only: set[str] | None = None) -> str:
    """The reading copy for agents: IDs inline, figures in place and in native image form."""
    if docs_only:
        src = only(src, docs_only)
    m = src["meta"]
    docs = {x["id"]: x for x in m.get("docs", [])}
    if docs:
        out = ["# " + (m["title"] if not docs_only else ", ".join(x["name"] for x in docs.values())), ""]
        group = None
        for x in docs.values():
            if x.get("group") and x["group"] != group:
                group = x["group"]
                out += ["", f"Group: {group}", ""]
            out.append(f"- {x['id']}: {x['name']}, {x['words']} words" + (f", changed {x['updated']}" if x.get("updated") else "") + f". {x['url'] or x['path']}")
        if m.get("empty") and not docs_only:
            out += ["", "Empty documents: " + ", ".join(m["empty"])]
        out.append("")
    else:
        out = [f"# {m.get('title') or 'Source'}", "", f"Source: {m.get('url') or m.get('path')}", ""]
    after: dict[str, list[dict]] = {}
    for f in src["figures"]:
        after.setdefault(f["after"], []).append(f)

    def emit(f: dict) -> None:
        out.append("")
        out.append(f"![{f['id']}]({f.get('view') or f.get('native', {}).get('path', '')})")
        bits = [f"figure {f['id']}", f.get("kind", ""), f.get("state", ""), *(f.get("flags") or [])]
        out.append("> [" + ", ".join(x for x in bits if x) + "]")
        if f.get("frames"):
            out.append("> frames, in time order: " + ", ".join(f["frames"]))
        for k, v in figure_text(f).items():
            lines = v.splitlines()
            shown = " / ".join(lines[:60]) + (f" / (+{len(lines) - 60} lines)" if len(lines) > 60 else "")
            out.append(f"> {k}: {shown}")
        if f.get("figure_only_numbers"):
            out.append("> numbers that no sentence contains: " + ", ".join(f["figure_only_numbers"][:60]))
        if f.get("links"):
            out.append("> link candidates: " + ", ".join(f"{x['s']} ({x['score']:.2f})" for x in f["links"][:4]))
        out.append("")

    for f in after.get("", []):
        emit(f)
    last = None
    doc = None
    for s in src["sentences"]:
        if docs and s["doc"] != doc:
            doc = s["doc"]
            out += ["", "---", "", f"# Document {doc}: {docs[doc]['name']}", ""]
        if s["block"] != last:
            out.append("")
            last = s["block"]
        if s["kind"] == "heading":
            out.append("#" * max(2, s["level"]) + f" {s['text']} [{s['id']}]")
        elif s["kind"] == "code":
            out += [f"[{s['id']}] code:", f"```{s.get('lang', '')}", s["text"], "```"]
        else:
            pre = {"item": "- ", "quote": "> ", "row": "| "}.get(s["kind"], "")
            out.append(f"{pre}[{s['id']}] {s['text']}")
        for f in after.get(s["id"], []):
            emit(f)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)) + "\n"


def load_verdicts(d: Path) -> dict[str, dict]:
    """Verdicts by key. Several checkers can each write one file in verify.d."""
    out: dict[str, dict] = {}
    for p in [d / "verify.json", *sorted((d / "verify.d").glob("*.json"))]:
        if p.exists():
            out.update({v["key"]: v for v in json.loads(p.read_text(encoding="utf-8"))})
    return out


def outline(d: Path) -> list[str]:
    """Documents and headings with sentence ranges and words, to plan the reading and the sections."""
    src = load(d)
    docs = {x["id"]: x for x in src["meta"].get("docs", [])}
    out: list[str] = []
    rows: list[list] = []
    group = doc = None
    for s in src["sentences"]:
        if s.get("doc") != doc:
            doc = s.get("doc")
            x = docs.get(doc or "", {})
            if x.get("group") and x["group"] != group:
                group = x["group"]
                rows.append(["", "", 0, f"# {group}"])
            if x:
                rows.append([s["id"], s["id"], 0, f"{x['id']} {x['name']}, {x['words']} words, {x['figures']} figures" + (f", changed {x['updated']}" if x.get("updated") else "")])
        if s["kind"] == "heading":
            rows.append([s["id"], s["id"], 0, "  " * s["level"] + s["text"]])
        elif rows:
            rows[-1][1] = s["id"]
            rows[-1][2] += len(s["text"].split())
    for a, b, n, text in rows:
        out.append(text if not a else f"{a}-{b} {n or '':>6} {text}")
    return out
