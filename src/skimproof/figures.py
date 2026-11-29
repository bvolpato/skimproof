"""Native figure files plus a raster view that vision models accept."""

from __future__ import annotations

import io
import mimetypes
import re
from pathlib import Path

from PIL import Image, ImageSequence

from .bundle import sha256

# Current Claude models read images up to 2576 px on the long edge. Larger views are downscaled by the API.
MAX_EDGE = 2576
EXT = {
    "image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif", "image/webp": ".webp",
    "image/svg+xml": ".svg", "image/avif": ".avif", "image/bmp": ".bmp",
}


def sniff(data: bytes, hint: str = "") -> str:
    head = data[:512].lstrip()
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[4:12] in (b"ftypavif", b"ftypavis"):
        return "image/avif"
    if head[:5] == b"<?xml" or head[:4] == b"<svg" or b"<svg" in data[:2048]:
        return "image/svg+xml"
    return (hint or "application/octet-stream").split(";")[0]


def store_native(d: Path, fid: str, data: bytes, mime: str = "", url: str = "") -> dict:
    """Keep the original bytes. Nothing is re-encoded."""
    mime = sniff(data, mime or mimetypes.guess_type(url)[0] or "")
    p = d / "figures" / fid / f"original{EXT.get(mime, '.bin')}"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return {"path": str(p.relative_to(d)), "mime": mime, "sha256": sha256(data), "bytes": len(data), "url": url}


def fit(im: Image.Image) -> Image.Image:
    if im.mode not in ("RGB", "L"):
        rgba = im.convert("RGBA")
        bg = Image.new("RGB", rgba.size, "white")
        bg.paste(rgba, mask=rgba.split()[-1])
        im = bg
    if max(im.size) > MAX_EDGE:
        k = MAX_EDGE / max(im.size)
        im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    return im


def save_png(d: Path, fid: str, name: str, im: Image.Image) -> str:
    p = d / "figures" / fid / f"{name}.png"
    p.parent.mkdir(parents=True, exist_ok=True)
    fit(im).save(p, compress_level=4)
    return str(p.relative_to(d))


def raster_views(d: Path, f: dict, data: bytes) -> None:
    """Set view, frames, size, and state for a raster file. Animated files get frames in time order."""
    im = Image.open(io.BytesIO(data))
    f["size"] = list(im.size)
    n = getattr(im, "n_frames", 1)
    if n > 1:
        # Open a fresh handle: seeking an ImageSequence twice is unreliable for GIF.
        picks = sorted({0, n // 4, n // 2, (3 * n) // 4, n - 1})
        frames = []
        for i, fr in enumerate(ImageSequence.Iterator(Image.open(io.BytesIO(data)))):
            if i in picks:
                frames.append(save_png(d, f["id"], f"frame-{len(frames) + 1}", fr.convert("RGBA")))
        f["frames"] = frames
        f["view"] = frames[-1]
        f["state"] = "animated: view is the last frame"
    else:
        rows = stack(im)
        f["view"] = save_png(d, f["id"], "view", rows or im)
        f["state"] = f"wide: the view is cut into {round(im.width / rows.width)} rows, left to right, then down" if rows else "static"
        if rows and rows.width <= MAX_EDGE:
            return
    if max(im.size) > MAX_EDGE:
        f.setdefault("flags", []).append("view is downscaled, native is larger")


def stack(im: Image.Image) -> Image.Image | None:
    """A very wide drawing becomes unreadable when it is scaled down. Cut it into rows with a small overlap."""
    w, h = im.size
    if w <= MAX_EDGE or w < 6 * h:
        return None
    n = min(8, -(-w // 2400))
    step, lap = -(-w // n), 60
    rgba = im.convert("RGBA")
    out = Image.new("RGB", (step + lap, n * h + (n - 1) * 24), "#d0d0d0")
    for i in range(n):
        tile = rgba.crop((i * step, 0, min(w, (i + 1) * step + lap), h))
        white = Image.new("RGB", (step + lap, h), "white")
        white.paste(tile, mask=tile.split()[-1])
        out.paste(white, (0, i * (h + 24)))
    return out


def svg_text(data: bytes) -> list[str]:
    s = data.decode("utf-8", "replace")
    out = []
    for m in re.finditer(r"<text\b[^>]*>(.*?)</text>", s, re.DOTALL):
        t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m[1])).strip()
        if t:
            out.append(t)
    return out


def guess_decorative(f: dict) -> str:
    """A hint for the agent, never a decision. Every figure still needs an entry in the ledger."""
    lay = f.get("layers", {})
    name = str(f.get("src", "")).split("?")[0].rsplit("/", 1)[-1]
    blob = f"{name} {lay.get('alt') or ''}".lower()
    if f.get("ariaHidden") or lay.get("alt") == "" and not lay.get("caption"):
        return "empty alt text"
    if re.search(r"avatar|\blogo\b|badge|headshot|gravatar|\bicon\b|emoji", blob):
        return "name suggests a logo, badge, or portrait"
    if re.search(r"\b(?:hero|banner|thumbnail|og)\b", blob):
        return "name suggests a hero image"
    return ""
