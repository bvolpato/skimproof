import json
import re

from PIL import Image

from skimproof import checks
from skimproof.bundle import expand, load_ledger, load_verdicts, outline
from skimproof.capture import ingest
from skimproof.figures import stack
from skimproof.text import front_matter, split_documents
from skimproof.verify import write_pairs


def test_front_matter_also_one_level_down():
    meta, body = front_matter('---\nwiki:\n  title: "A: b"\n  url: https://x.example/p/1\nupdated: 2026-01-02T03:04:05Z\n---\n\n# Text\n')
    assert meta["title"] == "A: b" and meta["url"].endswith("/1") and meta["updated"].startswith("2026-01-02") and body.strip() == "# Text"
    assert front_matter("# No front matter\n---\nx: y\n")[0] == {}


def test_a_stream_of_documents_is_split():
    assert len(split_documents("# A\n\n<!-- some-tool:next-doc -->\n\n# B\n")) == 2
    assert len(split_documents("# A\n\nThe text <!-- next-doc --> inside a line stays.\n")) == 1


def test_a_folder_becomes_a_grouped_set(tmp_path):
    d = tmp_path / "in"
    (d / "data").mkdir(parents=True)
    (d / "evals").mkdir()
    (d / "data" / "1.md").write_text("---\ntitle: Formats\nurl: https://x.example/formats\nupdated: 2026-03-04\n---\nA row is one question.\n")
    (d / "evals" / "1.md").write_text("# Scores\n\nOne score is 9.\n\n<!-- t:next-doc -->\n\n# More\n\nTwo scores are 8.\n")
    (d / "evals" / "2.md").write_text("---\ntitle: Nothing here\n---\n")
    src = ingest(str(d), tmp_path / "b", run_ocr=False)
    docs = src["meta"]["docs"]
    assert [(x["name"], x["group"]) for x in docs][0] == ("Formats", "data") and docs[0]["url"] == "https://x.example/formats" and docs[0]["updated"] == "2026-03-04"
    assert [x["group"] for x in docs] == ["data", "evals", "evals"]
    assert src["meta"]["empty"] == ["Nothing here"]
    assert (tmp_path / "b" / docs[0]["id"] / "source.md").exists()
    assert str(tmp_path) not in (tmp_path / "b" / "source.json").read_text()
    assert any("Formats" in x for x in outline(tmp_path / "b"))


def part(d, name, docs, sid, text, uid, **kw):
    (d / "ledger.d").mkdir(exist_ok=True)
    (d / "ledger.d" / f"{name}.json").write_text(json.dumps({"docs": docs, "units": [{"id": uid, "tier": "must", "type": "claim", "text": text, "anchors": [{"s": sid, "quote": text}]}], **kw}))


def test_parts_merge_and_each_part_answers_for_its_documents(tmp_path):
    (tmp_path / "a.md").write_text("# A\n\nDelay is 9 ms. It is not tested.")
    (tmp_path / "b.md").write_text("# B\n\nSize is 12 GB.")
    d = tmp_path / "set"
    src = ingest([str(tmp_path / "a.md"), str(tmp_path / "b.md")], d, run_ocr=False)
    ids = {s["text"]: s["id"] for s in src["sentences"]}
    part(d, "one", ["d1"], ids["Delay is 9 ms."], "Delay is 9 ms.", "u101", writeoffs=[{"ids": [ids["Delay is 9 ms."] + "-" + ids["It is not tested."]], "reason": "detail: tests", "rest": True}])
    assert [i.code for i in checks.run(d, "ledger", "one")] == ["risky-writeoff"]  # nothing about d2, and no double booking
    assert "unaccounted" in {i.code for i in checks.run(d, "ledger")}
    part(d, "two", ["d2"], ids["Size is 12 GB."], "Size is 12 GB.", "u201")
    assert [u["id"] for u in load_ledger(d)["units"]] == ["u101", "u201"]
    assert "unaccounted" not in {i.code for i in checks.run(d, "ledger")}
    (d / "brief.md").write_text("# T\n## Answer\nDelay is 9 ms. [u101]\nSize is 12 GB. [u201]\n")
    assert "2 pairs" not in write_pairs(d, split=1) and (d / "pairs-2.md").exists()
    key = (d / "pairs-1.md").read_text().split("## ")[1][:12]
    (d / "verify.d").mkdir()
    (d / "verify.d" / "1.json").write_text(json.dumps([{"key": key, "verdict": "SUPPORTED", "why": ""}]))
    assert load_verdicts(d)[key]["verdict"] == "SUPPORTED" and ": 1 pairs" in write_pairs(d, new=True) and not (d / "pairs-2.md").exists()


def test_rest_covers_only_what_is_left():
    assert expand(["s0001-s0003", "s0009"]) == ["s0001", "s0002", "s0003", "s0009"]


def test_a_very_wide_drawing_is_cut_into_rows():
    im = stack(Image.new("RGB", (8000, 320), "white"))
    assert im.width < 2576 and im.height > 4 * 320
    assert stack(Image.new("RGB", (3000, 2000))) is None


def test_notes_name_places_and_documents_for_a_reader(tmp_path):
    from skimproof.render import _Source

    (tmp_path / "a.md").write_text("# A\n\nDelay is 9 ms.")
    (tmp_path / "b.md").write_text("# B\n\nDelay is 12 ms.")
    src = ingest([str(tmp_path / "a.md"), str(tmp_path / "b.md")], tmp_path / "set", run_ocr=False)
    a, b = (s["id"] for s in src["sentences"] if s["kind"] == "para")
    note = _Source(src).note(f"d1 says 9 ms ({a}) (u12); {b} says 12 ms.")
    assert re.sub(r" title=\"[^\"]*\"", "", note) == "a.md says 9 ms (<span>a.md, sentence 1</span>); <span>b.md, sentence 1</span> says 12 ms."


def test_the_whole_brief_has_the_last_word(tmp_path):
    (tmp_path / "a.md").write_text("# A\n\nDelay is 9 ms. It is fast.")
    (tmp_path / "b.md").write_text("# B\n\nSize is 12 GB.")
    d = tmp_path / "set"
    src = ingest([str(tmp_path / "a.md"), str(tmp_path / "b.md")], d, run_ocr=False)
    ids = {s["text"]: s["id"] for s in src["sentences"]}
    part(d, "one", ["d1"], ids["Delay is 9 ms."], "Delay is 9 ms.", "u101", writeoffs=[{"ids": [ids["It is fast."]], "reason": "detail: speed"}])
    (d / "ledger.json").write_text(json.dumps({"title": "T", "units": [{"id": "u701", "tier": "must", "type": "claim", "text": "It is fast.", "anchors": [{"s": ids["It is fast."], "quote": "It is fast."}]}], "override": {"tiers": {"u101": "could"}}}))
    L = load_ledger(d)
    assert {u["id"]: u["tier"] for u in L["units"]} == {"u701": "must", "u101": "could"} and L["writeoffs"][0]["ids"] == []
    assert "double-booked" not in {i.code for i in checks.run(d, "ledger")}
