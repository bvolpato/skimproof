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
    assert '<span class="tag" title="A condition or a caveat that the source states">Limit</span>' in page
    assert "**" not in re.sub(r"<script.*?</script>|<style.*?</style>", "", page, flags=re.S)
    assert "An independent reader: supported." in page


def test_brief_text_cannot_inject_markup(tmp_path):
    from skimproof.render import _rich

    assert _rich("<b>x</b> **y** `<i>`") == "&lt;b&gt;x&lt;/b&gt; <strong>y</strong> <code>&lt;i&gt;</code>"
