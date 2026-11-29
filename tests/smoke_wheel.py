"""Run the installed package, not the checkout: uv run --isolated --no-project --with dist/*.whl python -I tests/smoke_wheel.py"""

import re
import tempfile
from pathlib import Path

import skimproof

assert "site-packages" in skimproof.__file__, skimproof.__file__
with tempfile.TemporaryDirectory() as tmp:
    page = Path(tmp) / "a.html"
    page.write_text("<title>Pump</title><article><h1>Pump</h1><p>The pump moves at most 40 liters. Do not run it dry.</p><svg width='300' height='200' role='img' aria-label='A pump'><rect width='300' height='200'/><text x='20' y='50'>40 liters</text></svg></article>")
    r = skimproof.skim(page, Path(tmp) / "b", llm=lambda p: "# Pump\n## Answer\nIt moves at most 40 liters. [" + re.search(r"\[(\d+)\] The pump", p)[1] + "]")
    assert r.page and r.page.stat().st_size > 10_000 and not r.errors and r.statements[0].quotes[0].text == "The pump moves at most 40 liters.", r
    print(f"ok: skimproof {skimproof.__version__}, {len(r.bundle.source['figures'])} figure, {r.page.stat().st_size:,} bytes")
