"""Local OCR. Two engines are separate layers because they fail in different places."""

from __future__ import annotations

import logging
import re
import sys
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


_NUM = re.compile(r"\d[\d,]*\.?\d*\s?(?:%|[kKMGTB]\b|ms\b)?")


def numbers(text: str) -> set[str]:
    return {re.sub(r"\s", "", m).rstrip(".,").replace(",", "") for m in _NUM.findall(text)}


def disagreements(layers: dict[str, list[dict]]) -> list[str]:
    """Numbers that only one engine saw. An agent must look at the image before it uses one."""
    if len(layers) < 2:
        return []
    sets = [numbers(" ".join(x["text"] for x in rows)) for rows in layers.values()]
    return sorted(set.union(*sets) - set.intersection(*sets))
