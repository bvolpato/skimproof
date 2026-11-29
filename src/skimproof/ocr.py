"""Local OCR. Two engines are separate layers because they fail in different places."""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

from PIL import Image


@lru_cache(maxsize=1)
def _rapid():
    from rapidocr import RapidOCR

    log = logging.getLogger("RapidOCR")
    log.handlers.clear()
    log.propagate = False
    return RapidOCR(params={"Global.log_level": "error"})


def available() -> list[str]:
    out = []
    try:
        import rapidocr  # noqa: F401

        out.append("rapidocr")
    except ImportError:
        pass
    if sys.platform == "darwin":
        try:
            import ocrmac  # noqa: F401

            out.append("apple-vision")
        except ImportError:
            pass
    return out


def engines(mode: str) -> list[str]:
    """none, fast (one engine), or both. Two engines show which numbers to look at again, but they take several seconds for each image."""
    have = available()
    if mode == "none" or not have:
        return []
    return have if mode == "both" else [have[-1]]


def read(path: Path, use: list[str] | None = None) -> dict[str, list[dict]]:
    """Return {engine: [{text, conf, box}]}. Boxes are x, y, w, h as fractions of the image, top-left origin."""
    out: dict[str, list[dict]] = {}
    w, h = Image.open(path).size
    for engine in available() if use is None else use:
        try:
            if engine == "rapidocr":
                r = _rapid()(str(path))
                rows = []
                for box, text, conf in zip(r.boxes if r.boxes is not None else [], r.txts or [], r.scores or [], strict=False):
                    xs, ys = [float(p[0]) for p in box], [float(p[1]) for p in box]
                    b = [min(xs) / w, min(ys) / h, (max(xs) - min(xs)) / w, (max(ys) - min(ys)) / h]
                    rows.append({"text": text.strip(), "conf": round(float(conf), 3), "box": [round(v, 4) for v in b]})
            else:
                from ocrmac import ocrmac

                rows = []
                for text, conf, (x, y, bw, bh) in ocrmac.OCR(str(path), recognition_level="accurate").recognize():
                    rows.append({"text": text.strip(), "conf": round(float(conf), 3), "box": [round(v, 4) for v in (x, 1 - y - bh, bw, bh)]})
            out[engine] = sorted((x for x in rows if x["text"]), key=lambda x: (round(x["box"][1], 2), x["box"][0]))
        except Exception as e:  # OCR is evidence, not a gate. Record the failure and continue.
            logging.getLogger("skimproof").warning("OCR engine %s failed on %s: %s", engine, path, e)
    return out


def read_all(paths: list[Path], use: list[str]) -> list[dict[str, list[dict]]]:
    """Several images at a time. OCR holds the interpreter lock, so they need several processes."""
    if len(paths) < 4 or not use:
        return [read(p, use) for p in paths]
    n = min(4, len(paths))
    here = str(Path(__file__).resolve().parent.parent)
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(x for x in (here, os.environ.get("PYTHONPATH")) if x)}

    def some(mine: list[Path]) -> list[dict]:
        # A new interpreter, and not a process pool: a pool runs the script of the caller again.
        job = json.dumps([use, [str(Path(p).absolute()) for p in mine]])
        r = subprocess.run([sys.executable, "-P", "-c", "from skimproof.ocr import _worker; _worker()"], input=job, capture_output=True, text=True, env=env)
        if r.returncode:
            raise RuntimeError(f"OCR stopped: {r.stderr.strip()[-400:]}")
        return json.loads(r.stdout.splitlines()[-1])

    out: list[dict] = [{}] * len(paths)
    with ThreadPoolExecutor(n) as pool:
        for i, got in enumerate(pool.map(some, [paths[i::n] for i in range(n)])):
            out[i::n] = got
    return out


def _worker() -> None:
    use, paths = json.loads(sys.stdin.read())
    print("\n" + json.dumps([read(Path(p), use) for p in paths]))


def page_text(lines: list[dict]) -> str:
    """Lines of one page, from top to bottom, with indents. Pieces on one height are one line, and columns stay apart."""
    if not lines:
        return ""
    left = min(x["box"][0] for x in lines)
    size = sorted(x["box"][2] / max(1, len(x["text"])) for x in lines)[len(lines) // 2] or 0.01
    right = [x for x in lines if x["box"][0] > 0.48 and len(x["text"].split()) >= 3]
    first = [x for x in lines if x["box"][0] + x["box"][2] < 0.55 and len(x["text"].split()) >= 3]
    if min(len(right), len(first)) > 0.3 * len(lines):  # two columns
        a = [x for x in lines if x["box"][0] <= 0.48]
        return page_text_rows(a, left, size) + "\n" + page_text_rows([x for x in lines if x["box"][0] > 0.48], min(x["box"][0] for x in right), size)
    return page_text_rows(lines, left, size)


def page_text_rows(lines: list[dict], left: float, size: float) -> str:
    rows: list[list[dict]] = []
    for x in sorted(lines, key=lambda x: x["box"][1]):
        mid = x["box"][1] + x["box"][3] / 2
        if rows and rows[-1][0]["box"][1] <= mid <= rows[-1][0]["box"][1] + rows[-1][0]["box"][3]:
            rows[-1].append(x)
        else:
            rows.append([x])
    out = []
    for r in rows:
        r.sort(key=lambda x: x["box"][0])
        out.append(" " * max(0, round((r[0]["box"][0] - left) / size)) + " ".join(x["text"] for x in r))
    return "\n".join(out)


_NUM = re.compile(r"\d[\d,]*\.?\d*\s?(?:%|[kKMGTB]\b|ms\b)?")


def numbers(text: str) -> set[str]:
    return {re.sub(r"\s", "", m).rstrip(".,").replace(",", "") for m in _NUM.findall(text)}


def disagreements(layers: dict[str, list[dict]]) -> list[str]:
    """Numbers that only one engine saw. An agent must look at the image before it uses one."""
    if len(layers) < 2:
        return []
    sets = [numbers(" ".join(x["text"] for x in rows)) for rows in layers.values()]
    return sorted(set.union(*sets) - set.intersection(*sets))
