"""A quick brief cites source sentences and needs no ledger."""

import json

import pytest

from skimproof import checks, cli, plan
from skimproof.bundle import SkimError, to_read
from skimproof.ingest import ingest
from skimproof.render import render
from skimproof.verify import write_sheets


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
    keys = [x[:12] for x in write_sheets(d)[0].read_text().split("\n## ")[1:]]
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
    plan.make(d, 800, purpose="an engineer")
    task = (d / "task.md").read_text()
    assert "an engineer" in task and all((d / "parts" / f"{i:02d}.task.md").exists() and f"parts/{i:02d}.brief.md" in task for i in range(1, len(parts) + 1))
    plan.make(d, 100_000)
    assert "read.md" in (d / "task.md").read_text() and not list((d / "parts").glob("*.task.md"))


def test_a_reader_that_wrote_nothing_stops_the_page(tmp_path):
    d, _ = bundle(tmp_path, GOOD)
    (d / "parts").mkdir()
    for i in ("01", "02"):
        (d / "parts" / f"{i}.task.md").write_text("task")
    assert cli.main(["build", str(d)]) == 0  # one agent read everything by itself
    (d / "brief.html").unlink()
    (d / "parts" / "01.brief.md").write_text("A fact. [2]")
    (d / "parts" / "02.brief.md").write_text("I cannot read this part.")
    assert cli.main(["build", str(d)]) == 1 and not (d / "brief.html").exists()
    (d / "parts" / "02.brief.md").write_text("| a | b | [3 4-5]")
    assert cli.main(["build", str(d)]) == 0 and (d / "brief.html").exists()


def test_the_two_commands_from_a_file_to_a_page(tmp_path, capsys):
    (tmp_path / "a.md").write_text("# A\n\nDelay is at most 9 ms. Do not use it for alerts.\n")
    d = tmp_path / "a.skim"
    assert cli.main(["capture", str(tmp_path / "a.md"), "-o", str(d), "--ocr", "none"]) == 0
    assert f"Follow {d.absolute() / 'task.md'}" in capsys.readouterr().out
    assert cli.main(["build", str(d)]) == 1 and "task.md" in capsys.readouterr().out
    n = {s["text"]: int(s["id"][1:]) for s in json.loads((d / "source.json").read_text())["sentences"]}["Delay is at most 9 ms."]
    (d / "brief.md").write_text(f"# T\n## Answer\nDelay is at most 12 ms. [{n}]\n")
    assert cli.main(["build", str(d)]) == 1 and not (d / "brief.html").exists()
    (d / "brief.md").write_text(f"# T\n## Answer\nDelay is at most 9 ms. [{n}]\n")
    assert cli.main(["build", str(d)]) == 0 and "Do not use it for alerts." in capsys.readouterr().out and "Do not use it for alerts." in (d / "checks.md").read_text()
    # What a second reader found is shown on the page, and does not stop it.
    sheet = next((d / "verify.d").glob("*.md"))
    key = sheet.read_text().split("\n## ")[1][:12]
    sheet.with_suffix(".json").write_text(json.dumps([{"key": key, "verdict": "UNSUPPORTED", "why": "no"}]))
    (d / "brief.html").unlink()
    assert cli.main(["build", str(d)]) == 1 and "not supported" in (d / "brief.html").read_text().lower()


def test_a_fence_that_does_not_close_hides_nothing(tmp_path):
    d, _ = bundle(tmp_path, "# T\n## Answer\nDelay is at most 9 ms. [{n1}]\n```sh [{n6}]\nrun --fast\nDelay is 99 ms. [{n1}]\n")
    assert "code" in {i.code for i in checks.run(d) if i.level == "error"}


def test_what_is_not_a_statement_does_not_pass(tmp_path):
    n = 0
    for brief, code in [("", "empty"), ("# I cannot help with that request.", "empty"), ("# T\n## Answer\n## Delay is at most 9 ms\n", "empty"), ("# T\n## Answer\nDelay is at most 9 ms. [{n3}-{n1}]\n", "unknown-sentence"), ("# T\n## Answer\nDelay is at most 9 ms. [{n1}]\n![x](f01) Keep in mind: it fails. [{n2}]\n", "figure-text"), ("# T\n## Recall notices\nDelay is at most 12 ms. [{n1}]\n", "number")]:
        n += 1
        (tmp_path / str(n)).mkdir()
        d, _ = bundle(tmp_path / str(n), brief)
        assert code in {i.code for i in checks.run(d) if i.level == "error"}, brief
    d, _ = bundle(tmp_path, "# 99 facts\n## Answer\nDelay is at most 9 ms. [{n1}]\n")
    assert [i.where for i in checks.run(d) if i.code == "heading"] == ["line 1"]


def test_a_changed_unit_or_a_lost_flag_is_an_error(tmp_path):
    text = "# A\n\nIt holds 5 KB. Errors fell by 12%. It serves 40 clients in 1.5M requests. It makes three retries. The trial took 48 to 9 minutes.\n\n```sh\n$ rm -r x --dry-run  # safe\nnext \\\n  --two\n```\n"
    good = ["It holds 5 KB. [{n1}]", "Errors fell by 12 percent. [{n2}]", "It serves 40 clients in 1.5 million requests. [{n3}]", "It makes 3 retries. [{n4}]", "It took 48 minutes. [{n5}]", "```sh [{n6}]\nrm -r x --dry-run\n```", "```sh [{n6}]\nnext \\\n--two\n```"]
    bad = [("It holds 5 GB. [{n1}]", "unit"), ("Errors fell by 12 points. [{n2}]", "unit"), ("It serves 40 million clients. [{n3}]", "unit"), ("It serves 1.5B requests. [{n3}]", "unit"), ("It makes five retries. [{n4}]", "number-word"), ("```sh [{n6}]\nrm -r x\n```", "code"), ("```sh [{n6}]\nnext \\\n```", "code")]
    for i, (line, code) in enumerate([(x, "") for x in good] + bad):
        (tmp_path / str(i)).mkdir()
        d, _ = bundle(tmp_path / str(i), f"# T\n## Answer\n{line}\n", text)
        got = {x.code for x in checks.run(d) if x.level == "error" or x.code == "number-word"}
        assert got == ({code} if code else set()), (line, got)


def test_a_name_in_a_title_is_not_a_quantity(tmp_path):
    text = "# RFC 9113: HTTP/2\n\nA client opens a stream. It runs over TLS 1.2 in most cases.\n"
    for i, (line, code) in enumerate([("In HTTP/2 (RFC 9113), a client opens a stream. [{n1}]", ""), ("It uses TLS 1.2. [{n2}]", ""), ("A client opens 2 streams. [{n1}]", "number"), ("HTTP/3 opens a stream. [{n1}]", "number"), ("HTTP/2.5 opens a stream. [{n1}]", "number"), ("RFC 91134 opens a stream. [{n1}]", "number")]):
        (tmp_path / str(i)).mkdir()
        d, _ = bundle(tmp_path / str(i), f"# T\n## Answer\n{line}\n", text)
        assert {x.code for x in checks.run(d) if x.level == "error"} == ({code} if code else set()), line


def test_a_changed_statement_gets_a_new_task_and_no_old_one_stays(tmp_path, capsys):
    d, _ = bundle(tmp_path, GOOD)
    cli.main(["build", str(d)])
    sheet = d / "verify.d" / "01.md"
    keys = [x[:12] for x in sheet.read_text().split("\n## ")[1:]]
    sheet.with_suffix(".json").write_text(json.dumps([{"key": k, "verdict": "SUPPORTED"} for k in keys]))
    assert cli.main(["build", str(d)]) == 0 and not list((d / "verify.d").glob("*.md"))
    good = (d / "brief.md").read_text()
    (d / "brief.md").write_text(good.replace("It is not tested on Windows.", "Windows is not tested."))
    capsys.readouterr()
    assert cli.main(["build", str(d)]) == 1
    out = capsys.readouterr().out
    assert "1 statements" not in out.replace("1 statement ", "") and f"Follow {d / 'verify.d' / '02.md'}" in out and (d / "brief.html").exists()
    (d / "brief.md").write_text(good.replace("9 ms", "12 ms"))
    cli.main(["build", str(d)])
    assert not list((d / "verify.d").glob("*.md"))  # a reader must not judge an old text


def test_a_bad_file_from_an_agent_is_an_error_and_not_a_crash(tmp_path, capsys):
    d, _ = bundle(tmp_path, GOOD)
    assert cli.main(["build", str(d)]) == 0
    key = next((d / "verify.d").glob("*.md")).read_text().split("\n## ")[1][:12]
    for text in ("not json", '{"verdicts": []}', '[{"key": "a"}]'):
        (d / "verify.d" / "01.json").write_text(text)
        assert cli.main(["build", str(d)]) == 1 and "json" in capsys.readouterr().out and not (d / "brief.html").exists()
    (d / "verify.d" / "01.json").write_text(f'```json\n[{{"key": "{key}", "verdict": "SUPPORTED"}}]\n```')
    cli.main(["build", str(d)])
    assert (d / "brief.html").exists()
    (d / "ledger.json").write_text('{"units": [')
    assert cli.main(["build", str(d)]) == 1 and cli.main(["build", str(d), "--part", "no such part"]) == 1


def test_force_keeps_the_old_bundle_and_never_its_brief(tmp_path):
    d, _ = bundle(tmp_path, GOOD)
    (d / "drawing.svg").write_text("<svg/>")
    (tmp_path / "a.md").write_text("# A\n\nDelay is at most 12 ms.\n")
    with pytest.raises(SkimError):
        ingest(str(tmp_path / "no.md"), d, run_ocr=False, force=True)
    assert (d / "brief.md").exists() and (d / "drawing.svg").exists()
    ingest(str(tmp_path / "a.md"), d, run_ocr=False, force=True)
    assert not (d / "brief.md").exists() and "12 ms" in (d / "read.md").read_text() and "9 ms" in (tmp_path / "b.old" / "read.md").read_text() and (tmp_path / "b.old" / "brief.md").exists()
    ingest(str(tmp_path / "a.md"), d, run_ocr=False, force=True)
    assert sorted(x.name for x in tmp_path.iterdir()) == ["a.md", "b", "b.old"]
    assert [s["text"] for s in ingest(str(tmp_path), tmp_path / "c", run_ocr=False)["sentences"]] == ["A", "Delay is at most 12 ms."]  # a bundle is not a source


def test_an_old_page_does_not_stay_next_to_a_brief_with_errors(tmp_path):
    d, _ = bundle(tmp_path, GOOD)
    assert cli.main(["build", str(d)]) == 0
    (d / "brief.md").write_text((d / "brief.md").read_text().replace("9 ms", "12 ms"))
    assert cli.main(["build", str(d)]) == 1 and not (d / "brief.html").exists()


def test_a_folder_name_with_a_tilde_or_a_space_works(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / "a.md").write_text("# A\n\nDelay is at most 9 ms.\n")
    assert cli.main(["capture", "~/a.md", "-o", "~/my skims/one", "--ocr", "none"]) == 0
    d = tmp_path / "my skims" / "one"
    assert f"build '{d}'" in (d / "task.md").read_text()
    assert cli.main(["build", "~/my skims/one"]) == 1 and f"Follow {d / 'task.md'}" in capsys.readouterr().out


def test_the_bundle_name_comes_from_the_source():
    names = [str(cli.bundle_name(x)) for x in ("https://x.example/blog/My%20Post.html?q=1", "https://x.example/", "docs/Plan B.pdf", "-")]
    assert names == ["my-post.skim", "x-example.skim", "plan-b.skim", "brief.skim"]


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
    (tmp_path / "a.md").write_text("# T\n\n" + "\n\n".join(f"## Part {i}\n\n" + " ".join(f"Fact {i} {j} is here." for j in range(40)) for i in range(12)))
    d = tmp_path / "b"
    ingest(str(tmp_path / "a.md"), d, run_ocr=False)
    plan.make(d, 500)
    (d / "parts" / "01.brief.md").write_text("work")
    with pytest.raises(SkimError):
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
