"""What a file or a folder says about itself: the first sentence of its docstring, or of the comment at its top."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import PurePosixPath

from .repo import File, Repo

_LEGAL = re.compile(r"copyright|licen[cs]ed?\b|spdx|all rights reserved|eslint|prettier|@ts-|pylint|noqa|type: ignore|-\*- |go:build|\+build|vim:|generated|clang-format|pragma|shellcheck|cspell|use strict|@flow|warranty|apache|free software|created by|this file is part|contributed by", re.IGNORECASE)
_MARK = re.compile(r"^[ \t]*(?:/\*\*?|\*/|\*|//[/!]?|#)[ \t]?|\*/", re.MULTILINE)


def sentence(text: str) -> str:
    """The first sentence, or nothing if it is legal text or an order to a tool."""
    s = re.sub(r"\{@\w+\s+([^}]*)\}", r"\1", re.sub(r"\s+", " ", text)).strip()
    m = re.match(r"(.{12,}?[.!?])(?:\s|$)", s)
    s = (m[1] if m else s)[:150].strip()
    return "" if len(s) < 12 or _LEGAL.search(s) or not re.search(r"[a-z]{3} ", s) else s


def about(f: File) -> str:
    head = f.text[:5000]
    if f.lang == "Python":
        m = re.match(r"(?:[ \t]*#[^\n]*\n|[ \t]*\n){0,40}[ \t]*[rRuU]?(\"\"\"|''')(.{0,1500}?)\1", head, re.DOTALL)
        return sentence(m[2]) if m else ""
    if f.lang == "Rust":
        return sentence(" ".join(re.findall(r"^//![ \t]?(.*)$", head, re.MULTILINE)[:6]))
    if f.lang in ("Shell", "Ruby"):
        return sentence(" ".join(x for x in re.findall(r"^#(?!!)[ \t]?(.*)$", head[:1500], re.MULTILINE)[:6] if not _LEGAL.search(x)))
    block: list[str] = []
    inside = False
    for line in [*head.split("\n")[:120], ""]:
        s = line.strip()
        comment = inside or s.startswith(("/*", "//"))
        if comment:
            if not block and s.startswith("//") and re.match(r"//(?:go:|\s*\+build|/ <reference)", s):
                continue
            block.append(line)
            inside = (inside or s.startswith("/*")) and "*/" not in s
            if inside or s.startswith("//"):
                continue
        if block:  # the end of a comment
            # The name of the file or of the project on a line of its own is not a sentence.
            said = sentence("\n".join(x for x in _MARK.sub("", "\n".join(block)).split("\n") if len(x.split()) > 2 or x.rstrip().endswith(".") and not re.fullmatch(r"\s*[\w+.-]+\.\s*", x)))
            if said and not re.match(r"[\w.]+\(|TODO|FIXME", said):
                return said
            block = []
        if s and not comment and not re.match(r"#!|['\"]use |package\b|import\b|using\b|namespace\b|#\s*(?:include|pragma|ifndef|define|if|endif)\b|export \* from|[)}\w\"'./{, ]*$", s):
            return ""
    return ""


def folders(r: Repo, said: dict[str, str]) -> dict[str, str]:
    """What a folder says: the comment of its package, the docstring of its __init__, or the first sentence of its README."""
    out: dict[str, str] = {}
    for f in r.of("source"):
        d = str(PurePosixPath(f.path).parent)
        if f.lang == "Go" and (m := re.search(r"^//[ \t]?(Package \w+ .{0,400}?)(?:\n(?!//)|\n//[ \t]*\n)", f.text[:6000], re.MULTILINE | re.DOTALL)):
            out.setdefault(d, sentence(re.sub(r"^Package (\w+)", r"\1", re.sub(r"\n//", " ", m[1]))))
        elif PurePosixPath(f.path).name in ("__init__.py", "mod.rs", "lib.rs", "index.ts", "package-info.java") and said.get(f.path):
            out.setdefault(d, said[f.path])
    for f in r.of("doc"):
        q = PurePosixPath(f.path)
        if re.match(r"readme", q.name, re.IGNORECASE) and str(q.parent) not in out:
            body = re.sub(r"^---\n.*?\n---\n|<[^>\n]*>|!\[[^\]]*\]\([^)]*\)|^\s*\[?!?\[[^\n]*$|^#[^\n]*$|^[ \t]*[|>=*-][^\n]*$", "", f.text[:4000], flags=re.MULTILINE | re.DOTALL)
            if s := sentence(body.strip().split("\n\n")[0] if body.strip() else ""):
                out[str(q.parent)] = s
    return {k: v for k, v in out.items() if v}


def names(defs: list, most: int = 3) -> str:
    """The main definitions of a file that says nothing."""
    size = Counter({(y.label if y.kind != "class" else y.name): (y.end - y.start) + (30 if y.kind in ("class", "interface") else 0) for y in defs if not y.test and y.kind in ("function", "method", "class", "interface") and not y.owner})
    return ", ".join(f"`{k}`" for k, _ in size.most_common(most))
