from pathlib import Path

import pytest

from skimproof.capture import ingest

TOY = Path(__file__).parent / "fixtures" / "toy"


@pytest.fixture(scope="module")
def src(tmp_path_factory):
    pytest.importorskip("playwright")
    out = tmp_path_factory.mktemp("bundle")
    return ingest(str(TOY / "index.html"), out / "toy", run_ocr=False), out / "toy"


@pytest.mark.browser
def test_text_is_not_duplicated_or_corrupted(src):
    data, _ = src
    texts = [s["text"] for s in data["sentences"]]
    assert sum(t.startswith("We ran Lanternfish on 36 buoys") for t in texts) == 1
    code = next(s["text"] for s in data["sentences"] if s["kind"] == "code")
    assert code.splitlines()[0] == "def next_hop(buoy, now):"
    assert "    best = None" in code


@pytest.mark.browser
def test_figures_keep_native_bytes_and_the_end_state(src):
    data, out = src
    figs = {f["src"]: f for f in data["figures"]}
    relay = figs["relay.svg"]
    assert (out / relay["native"]["path"]).read_bytes() == (TOY / "relay.svg").read_bytes()
    assert "38 of 40 delivered" in relay["layers"]["svg"]
    assert not any("12 of 40" in t for t in relay["layers"]["svg"])
    assert {"38", "40"} <= set(relay["figure_only_numbers"])
    assert any("decorative" in x for x in figs["hero.png"]["flags"])


@pytest.mark.browser
def test_bundle_has_no_local_paths(src):
    _, out = src
    assert str(Path.home()) not in (out / "source.json").read_text()


def test_a_site_extractor_that_returns_one_code_block_is_rejected():
    from skimproof.capture import _choose

    prose = "# T\n\n" + "This sentence is prose that a brief can cite. " * 20
    fenced = "# file.md\n\n```markdown\n" + prose + "\n```\n"
    assert _choose({"generic": prose, "site": fenced, "name": "GitHub"}, [])[0] == prose
    assert _choose({"generic": prose, "site": prose + "More.", "name": "X"}, [])[0] == prose + "More."
