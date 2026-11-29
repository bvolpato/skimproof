import json
import re
from pathlib import Path

from skimproof.render import render

DEMO = Path(__file__).parent.parent / "demos" / "lanternfish"


def test_page_counts_labels_and_markup(tmp_path):
    page = render(DEMO, tmp_path / "x.html", embed=False).read_text()
    marks = json.loads(re.search(r'id="marks">(.*?)</script>', page, re.S)[1])
    used = sum(not why for _, _, why in marks.values())
    assert f"used here ({used})" in page and f"left out ({len(marks) - used})" in page
    listed = sum(int(n) for n in re.findall(r"</summary>|<summary>(?:Details|Repeats[^<]*|Captions|Transitions|Links[^<]*|Examples|Boilerplate|Already[^<]*) <span>(\d+)</span>", page) if n)
    assert listed == len(marks) - used
    assert ">Keep in mind</span>" in page
    assert "**" not in re.sub(r"<script.*?</script>|<style.*?</style>", "", page, flags=re.S)
    assert "An independent reader: supported." in page


def test_brief_text_cannot_inject_markup(tmp_path):
    from skimproof.render import _rich

    assert _rich("<b>x</b> **y** `<i>`") == "&lt;b&gt;x&lt;/b&gt; <strong>y</strong> <code>&lt;i&gt;</code>"


def test_source_link_escapes_hyphens(tmp_path):
    import json

    from skimproof.bundle import build
    from skimproof.render import render
    from skimproof.text import parse_markdown

    src = build({"title": "T", "url": "https://example.com/a", "path": "", "kind": "html", "lang": "en"}, parse_markdown("# T\n\n--fast is optional."), [])
    (tmp_path / "source.json").write_text(json.dumps(src))
    (tmp_path / "ledger.json").write_text(json.dumps({"title": "T", "units": [{"id": "u01", "tier": "must", "type": "claim", "text": "x", "anchors": [{"s": src["sentences"][-1]["id"], "quote": "--fast is optional."}]}]}))
    (tmp_path / "brief.md").write_text("# T\n## Answer\n`--fast` is optional. [u01]\n")
    assert "#:~:text=%2D%2Dfast" in render(tmp_path).read_text()
