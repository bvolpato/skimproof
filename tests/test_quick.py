"""A quick brief cites source sentences and needs no ledger."""

import json

from skimproof import checks, plan
from skimproof.bundle import to_read
from skimproof.capture import ingest
from skimproof.render import render
from skimproof.verify import write_pairs


def bundle(tmp_path, brief, text="# A\n\nDelay is at most 9 ms. It is not tested on Windows. Do not use it for alerts.\n\n| Kernel | Until |\n|---|---|\n| 6.1 | 2025 |\n| 6.18 | 2028 |\n\n```sh\nrun --fast\nstop\n```\n"):
    (tmp_path / "a.md").write_text(text)
    d = tmp_path / "b"
    src = ingest(str(tmp_path / "a.md"), d, run_ocr=False)
    n = {s["text"]: int(s["id"][1:]) for s in src["sentences"]}
    (d / "brief.md").write_text(brief.format(**{f"n{i}": v for i, v in enumerate(n.values())}))
    return d, n


GOOD = "# Title here\n## Answer\nDelay is at most 9 ms. [{n1}]\nKeep in mind: It is not tested on Windows. [{n2}]\n### Kernels\n| Kernel | Until |\n|---|---|\n| 6.1 | 2025 | [{n4}]\n```sh [{n6}]\nrun --fast\n```\n"


def test_no_ledger_is_needed(tmp_path):
    d, _ = bundle(tmp_path, GOOD)
    assert not (d / "ledger.json").exists()
    assert [i for i in checks.run(d) if i.level == "error"] == []
    page = render(d).read_text()
    assert "<h1>Title here</h1>" in page and ">Keep in mind</span>" in page and "No second reader judged" in page
    assert "Keep in mind: It" not in page and "Delay is at most 9 ms." in page


def test_quick_brief_still_catches_drift(tmp_path):
    d, n = bundle(tmp_path, "# T\n## Answer\nDelay is 9 ms. [{n1}]\nDelay is at most 12 ms. [{n1}]\nSomething. [99]\nNothing cited.\n```sh [{n6}]\nrun --slow\n```\n")
    codes = {i.code for i in checks.run(d) if i.level == "error"}
    assert {"hedge", "number", "unknown-sentence", "uncited", "code"} <= codes


def test_ranges_and_old_ids_work(tmp_path):
    d, _ = bundle(tmp_path, "# T\n## Answer\nDelay is at most 9 ms, and it is not tested on Windows. [{n1}-{n2}]\nDo not use it for alerts. [s{n3:04d}]\n")
    assert [i for i in checks.run(d) if i.level == "error"] == []


def test_what_is_left_out_is_shown_with_the_strong_ones_first(tmp_path):
    d, n = bundle(tmp_path, "# T\n## Answer\nDelay is at most 9 ms. [{n1}]\n")
    assert any("Do not use it for alerts." in x for x in checks.risky(d))
    data = json.loads(render(d).read_text().split('id="data">')[1].split("</script>")[0])
    assert sum(bool(s[2]) for s in data[0]["s"]) == len(data[0]["s"]) - 1


def test_an_independent_reader_is_possible_but_not_required(tmp_path):
    d, _ = bundle(tmp_path, GOOD)
    write_pairs(d)
    keys = [x[:12] for x in (d / "pairs.md").read_text().split("## ")[1:]]
    (d / "verify.json").write_text(json.dumps([{"key": k, "verdict": "SUPPORTED", "why": ""} for k in keys]))
    assert [i for i in checks.run(d) if i.level == "error"] == []
    (d / "brief.md").write_text((d / "brief.md").read_text().replace("It is not tested on Windows.", "Windows is not tested."))
    assert "unverified" in {i.code for i in checks.run(d)}


def test_reading_copy_is_short_and_keeps_everything(tmp_path):
    d, n = bundle(tmp_path, GOOD)
    src = json.loads((d / "source.json").read_text())
    text = to_read(src)
    assert "| Kernel | Until |\n[" in text and text.count("Kernel") == 1
    for s in src["sentences"]:
        assert f"[{int(s['id'][1:])}]" in text or s["kind"] == "heading"
    assert len(text) < len((d / "source.md").read_text())


def test_plan_gives_each_sentence_to_one_reader(tmp_path):
    for k in "abcd":
        (tmp_path / f"{k}.md").write_text(f"# {k}\n\n" + "\n\n".join(f"## Part {i}\n\n" + " ".join(f"Fact {k} {i} {j} is here." for j in range(30)) for i in range(4)))
    d = tmp_path / "set"
    src = ingest([str(tmp_path / f"{k}.md") for k in "abcd"], d, run_ocr=False)
    parts = plan._parts(src, 800)
    ids = [s["id"] for p in parts for s in p]
    assert ids == [s["id"] for s in src["sentences"]] and 2 <= len(parts) <= 5
    out = plan.make(d, 800, purpose="an engineer")
    assert (d / "parts" / "01.task.md").exists() and "an engineer" in (d / "parts" / "edit.task.md").read_text() and len(out) == len(parts) + 2
    (d / "parts" / "01.brief.md").write_text("# x\n## Facts\nFact a 0 0 is here. [3]\n")
    assert "1 of" in plan.join(d) and "## Facts" in (d / "joined.md").read_text()
    assert plan.make(d, 100_000)[0].startswith("One reader")


def test_each_size_of_part_gives_each_sentence_to_one_reader():
    # A short last part joins the part before it. That must not change any other part.
    sizes = [400, 380, 420, 390, 410, 60]
    src = {"sentences": []}
    for i, n in enumerate(sizes):
        src["sentences"].append({"id": f"h{i}", "kind": "heading", "level": 2, "text": f"Part {i}"})
        src["sentences"] += [{"id": f"s{i}-{j}", "kind": "para", "text": "one two three four five six seven eight nine ten"} for j in range(n // 10)]
    ids = [s["id"] for s in src["sentences"]]
    for size in range(150, 900, 10):
        assert [s["id"] for p in plan._parts(src, size) for s in p] == ids


def test_a_plan_does_not_remove_the_work_of_readers(tmp_path):
    import pytest

    (tmp_path / "a.md").write_text("# T\n\n" + "\n\n".join(f"## Part {i}\n\n" + " ".join(f"Fact {i} {j} is here." for j in range(40)) for i in range(12)))
    d = tmp_path / "b"
    ingest(str(tmp_path / "a.md"), d, run_ocr=False)
    plan.make(d, 500)
    (d / "parts" / "01.brief.md").write_text("work")
    with pytest.raises(SystemExit):
        plan.make(d, 500)
    assert (d / "parts" / "01.brief.md").read_text() == "work"


def test_a_quote_that_starts_with_it_brings_the_sentence_before(tmp_path):
    d, n = bundle(tmp_path, "# T\n## Answer\nThe cache is off by default. [{n2}]\n", "# A\n\nThe cache keeps builds fast. It is off by default. Other text is here.\n")
    _, L = checks.load_brief(d, json.loads((d / "source.json").read_text()))
    assert [a["quote"] for a in L["units"][0]["anchors"]] == ["The cache keeps builds fast.", "It is off by default."]


def test_a_label_becomes_a_tag_and_the_line_starts_with_a_capital(tmp_path):
    d, n = bundle(tmp_path, "# T\n## Answer\nKeep in mind: **do not use** it for alerts. [{n3}]\nConflict: `run --fast` is shown. [{n6} {n1}]\n")
    brief, L = checks.load_brief(d, json.loads((d / "source.json").read_text()))
    said = [b["rich"] for b in brief if b["kind"] == "sentence"]
    assert said == ["**Do not use** it for alerts.", "`run --fast` is shown."] and [u["type"] for u in L["units"]] == ["caveat", "conflict"]


SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 40"><defs><marker id="a"/></defs><path d="M0 0L9 9" marker-end="url(#a)"/><text x="1" y="20">delay: {}</text></svg>'


def test_a_drawing_is_a_statement_with_quotes(tmp_path):
    d, n = bundle(tmp_path, "# T\n## Answer\nDelay is at most 9 ms. [{n1}]\n![The delay, at most 9 ms](delay.svg) [{n1}]\n")
    errors = lambda: [(i.code, i.text) for i in checks.run(d) if i.level == "error"]  # noqa: E731
    assert errors() and "no such file" in errors()[0][1]
    (d / "delay.svg").write_text(SVG.format("at most 9 ms"))
    assert errors() == []
    page = render(d).read_text()
    assert "Drawn for this brief" in page and "data:image/svg+xml;base64," in page
    (d / "delay.svg").write_text(SVG.format("12 ms"))
    assert any("12" in t for _, t in errors())
    (d / "delay.svg").write_text(SVG.format("9 ms").replace("</svg>", '<image href="https://x.example/a.png"/></svg>'))
    assert any("outside files" in t for _, t in errors())
