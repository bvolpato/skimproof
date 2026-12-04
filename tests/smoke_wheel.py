"""Run the installed package, not the checkout: uv run --isolated --no-project --with "skimproof[code] @ dist/*.whl" python -I tests/smoke_wheel.py"""

import json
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

with tempfile.TemporaryDirectory() as tmp:
    repo = Path(tmp) / "pump"
    for i, text in enumerate(("from b1 import spin\n\n\ndef main():\n    return spin(40)\n", "def spin(liters):\n    if liters > 40:\n        raise ValueError(liters)\n    return liters\n", "x = 1\n", "y = 2\n", "z = 3\n")):
        repo.mkdir(exist_ok=True)
        (repo / f"b{i}.py").write_text(text)
    (repo / "pyproject.toml").write_text('[project]\nname = "pump"\n')
    outline = {"parts": [{"name": "Start", "files": ["b0.py"]}, {"name": "Core", "files": ["b*.py"]}], "flows": [{"name": "A run", "start": "b0.py:4"}]}
    brief = "# Pump\n## Answer\n`main` spins 40 liters. [b0.py:4-5]\n## The parts\n| Part | Start with |\n| --- | --- |\n| Start | `main` [b0.py:4-5] |\n| Core | `spin` [b1.py:1-4] |\n## What happens when\n### A run\n1. Start `main` -> Core `spin`: refuses more than 40. [b0.py:5 -> b1.py:1-3]\n"
    r = skimproof.skim(repo, Path(tmp) / "b", llm=lambda p: json.dumps(outline) if "a JSON object that says how" in p else brief, ocr="none")
    assert r.page and not r.errors and "the syntax resolves 1" in r.page.read_text(), r
    print(f"ok: a repository, {r.page.stat().st_size:,} bytes")
