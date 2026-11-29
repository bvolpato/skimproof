#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow"]
# ///
"""Build the toy figures. All numbers are invented."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent


def font(size: int):
    return ImageFont.load_default(size)


def hero() -> None:
    im = Image.new("RGB", (1440, 400))
    d = ImageDraw.Draw(im)
    for y in range(400):
        d.line([(0, y), (1440, y)], fill=(20 + y // 8, 50 + y // 5, 80 + y // 4))
    im.save(HERE / "hero.png", optimize=True)


def delay() -> None:
    im = Image.new("RGB", (1440, 760), "white")
    d = ImageDraw.Draw(im)
    d.text((60, 30), "Median delay by zone (minutes)", fill="#111", font=font(40))
    zones = [("Inner (14 buoys)", 22, 6), ("Middle (11 buoys)", 47, 9), ("Outer (11 buoys)", 96, 15)]
    for i, (name, a, b) in enumerate(zones):
        y = 150 + i * 190
        d.text((60, y + 38), name, fill="#111", font=font(32))
        for k, (v, c, lab) in enumerate([(a, "#b9b4a8", "signal"), (b, "#0f6e56", "tide")]):
            yy = y + k * 62
            d.rectangle([420, yy, 420 + v * 9, yy + 48], fill=c)
            d.text((435 + v * 9, yy + 6), f"{v}  {lab}", fill="#111", font=font(32))
    im.save(HERE / "delay.png", optimize=True)


def relay() -> None:
    """A looping counter: 0, 12, 27, 38 of 40 delivered. Only the last state is the result."""
    steps = [(0, "0 of 40 delivered", "low tide"), (25, "12 of 40 delivered", "rising"), (50, "27 of 40 delivered", "rising"), (75, "38 of 40 delivered", "high tide")]
    css, body = [], []
    for i, (start, label, tide) in enumerate(steps):
        a, b = start, start + 24.9
        css.append(f"@keyframes k{i}{{0%{{opacity:0}}{max(a - 0.01, 0)}%{{opacity:{1 if a == 0 else 0}}}{a}%{{opacity:1}}{b}%{{opacity:1}}{b + 0.05}%{{opacity:0}}100%{{opacity:0}}}}")
        body.append(f'<g style="animation:k{i} 8s linear infinite"><text x="360" y="150" text-anchor="middle" font-size="40" font-weight="700" fill="#0f6e56">{label}</text><text x="360" y="200" text-anchor="middle" font-size="24" fill="#555">{tide}</text></g>')
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 260" width="720" height="260" font-family="sans-serif"><style>{"".join(css)}</style><rect width="720" height="260" fill="#f4f7f6"/><text x="30" y="46" font-size="22" font-weight="700" fill="#111">Relay over one tide</text>{"".join(body)}<text x="30" y="240" font-size="16" fill="#555">2 messages expired at the breakwater</text></svg>'
    (HERE / "relay.svg").write_text(svg)


if __name__ == "__main__":
    hero()
    delay()
    relay()
