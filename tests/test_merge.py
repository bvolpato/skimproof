from skimproof.bundle import build, merge, to_agent_markdown
from skimproof.capture import ingest
from skimproof.checks import context
from skimproof.render import render
from skimproof.text import parse_markdown
from skimproof.verify import write_pairs


def part(sub, target, md):
    return sub, target, build({"title": target, "url": "", "path": target, "kind": "markdown", "lang": "en"}, parse_markdown(md), [])


def test_ids_are_unique_and_context_stays_in_its_document():
    src = merge([part("d1", "x/one.md", "# A\n\nFirst. Last of one."), part("d2", "x/two.md", "# B\n\nFirst of two. Second.")])
    assert len({s["id"] for s in src["sentences"]}) == len(src["sentences"])
    first = next(s for s in src["sentences"] if s["text"] == "First of two.")
    around = context({"anchors": [{"s": first["id"], "quote": first["text"]}]}, src)
    assert "Last of one." not in around and "Second." in around
    assert [x["name"] for x in src["meta"]["docs"]] == ["one.md", "two.md"]
    assert "# Document d2: two.md" in to_agent_markdown(src)


def test_same_file_names_stay_apart():
    src = merge([part("d1", "a/README.md", "One."), part("d2", "b/README.md", "Two.")])
    assert [x["name"] for x in src["meta"]["docs"]] == ["README.md", "README.md (2)"]


def test_one_brief_from_two_files(tmp_path):
    import json

    (tmp_path / "a.md").write_text("# A\n\nDelay is at most 9 ms.")
    (tmp_path / "b.md").write_text("# B\n\nDelay is 12 ms.")
    d = tmp_path / "set"
    src = ingest([str(tmp_path / "a.md"), str(tmp_path / "b.md")], d, run_ocr=False)
    ids = {s["text"]: s["id"] for s in src["sentences"]}
    both = [{"s": ids["Delay is at most 9 ms."], "quote": "Delay is at most 9 ms."}, {"s": ids["Delay is 12 ms."], "quote": "Delay is 12 ms."}]
    (d / "ledger.json").write_text(json.dumps({"title": "T", "units": [{"id": "u01", "tier": "must", "type": "conflict", "text": "They disagree.", "anchors": both}]}))
    (d / "brief.md").write_text("# T\n## Answer\nOne says at most 9 ms and the other 12 ms. [u01]\n")
    write_pairs(d)
    pairs = (d / "pairs.md").read_text()
    assert "QUOTE (a.md, under 'A'): Delay is at most 9 ms." in pairs and "QUOTE (b.md, under 'B'): Delay is 12 ms." in pairs
    page = render(d).read_text()
    assert page.count('class="strip"') == 2 and "a.md, sentence 1" in page and "b.md, sentence 1" in page
    assert ">Documents disagree</span>" in page
    assert str(tmp_path) not in (d / "source.json").read_text()


def test_force_never_removes_a_folder_that_is_not_in_a_bundle(tmp_path):
    import pytest

    (tmp_path / "a.md").write_text("# A\n\nOne.")
    d = tmp_path / "data"
    (d / "d1").mkdir(parents=True)
    (d / "d1" / "mine.txt").write_text("keep")
    with pytest.raises(SystemExit):
        ingest(str(tmp_path / "a.md"), d, run_ocr=False, force=True)
    assert (d / "d1" / "mine.txt").read_text() == "keep"


def test_the_same_sentence_in_two_documents_keeps_both_names(tmp_path):
    import json

    for n in "ab":
        (tmp_path / f"{n}.md").write_text(f"# {n}\n\nStatus is green. More about {n}.")
    d = tmp_path / "set"
    src = ingest([str(tmp_path / "a.md"), str(tmp_path / "b.md")], d, run_ocr=False)
    both = [{"s": s["id"], "quote": s["text"]} for s in src["sentences"] if s["text"] == "Status is green."]
    (d / "ledger.json").write_text(json.dumps({"title": "T", "units": [{"id": "u01", "tier": "must", "type": "claim", "text": "Both are green.", "anchors": both}]}))
    (d / "brief.md").write_text("# T\n## Answer\nBoth pages say that the status is green. [u01]\n")
    write_pairs(d)
    pairs = (d / "pairs.md").read_text()
    assert "QUOTE (a.md, under 'a'): Status is green." in pairs and "QUOTE (b.md, under 'b'): Status is green." in pairs
