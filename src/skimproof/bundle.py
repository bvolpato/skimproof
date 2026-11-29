"""A bundle is a directory: source.json, source.md, and figures/ with native files."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from pathlib import Path

from .text import FIGURE_URL, Block, norm, split_sentences

SCHEMA = 1


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load(d: Path) -> dict:
    return json.loads((d / "source.json").read_text(encoding="utf-8"))


def save(d: Path, src: dict) -> None:
    (d / "source.json").write_text(json.dumps(src, indent=1, ensure_ascii=False), encoding="utf-8")
    (d / "source.md").write_text(to_agent_markdown(src), encoding="utf-8")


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
            parts = [b.text] if b.kind in ("code", "row") else split_sentences(b.text)
            for p in parts:
                sid += 1
                s = {"id": f"s{sid:04d}", "kind": b.kind, "block": bi, "text": p, "under": heading[-1] if heading else ""}
                if b.lang:
                    s["lang"] = b.lang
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
    meta["words"] = sum(len(s["text"].split()) for s in sentences if s["kind"] in ("para", "item", "quote"))
    meta["duplicate_blocks_dropped"] = dropped
    return {"meta": meta, "sentences": sentences, "figures": figures}


def figure_text(f: dict) -> dict[str, str]:
    """Every text layer of a figure, by provenance. These are the layers that anchors can quote."""
    layers = f.get("layers", {})
    out = {k: layers[k] for k in ("alt", "label", "title", "caption", "near", "svg") if layers.get(k)}
    for engine, lines in (layers.get("ocr") or {}).items():
        out[f"ocr:{engine}"] = "\n".join(x["text"] for x in lines)
    return {k: (v if isinstance(v, str) else "\n".join(v)) for k, v in out.items()}


def to_agent_markdown(src: dict) -> str:
    """The reading copy for agents: IDs inline, figures in place and in native image form."""
    m = src["meta"]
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
    for s in src["sentences"]:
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
