"""skimproof from Python. A function takes the place of the model."""

import asyncio
import json
import re
import subprocess
import sys

import pytest

import skimproof
from skimproof import plan

TEXT = "# Pump\n\nThe pump moves at most 40 liters. It is not tested in frost. Do not run it dry.\n"


@pytest.fixture
def source(tmp_path):
    (tmp_path / "pump.md").write_text(TEXT)
    return tmp_path / "pump.md"


def number(prompt, sentence):
    return re.search(rf"\[(\d+)\] {re.escape(sentence)}", prompt)[1]


def test_a_skim_with_one_model_call(source, tmp_path):
    seen = []

    def llm(prompt):
        seen.append(prompt)
        a, b = number(prompt, "The pump moves at most 40 liters."), number(prompt, "It is not tested in frost.")
        return f"```markdown\n# Pump\n## Answer\nIt moves at most 40 liters. [{a}]\nKeep in mind: it is not tested in frost. [{b}]\n```"

    r = skimproof.skim(source, tmp_path / "b", llm=llm, purpose="a plumber", ocr="none")
    assert len(seen) == 1 and "a plumber" in seen[0] and "read.md" not in seen[0] and "brief.html" not in seen[0]
    assert r.page == tmp_path / "b" / "brief.html" and r.page.exists() and r.errors == []
    assert [(s.kind, s.text) for s in r.statements] == [("claim", "It moves at most 40 liters."), ("caveat", "It is not tested in frost.")]
    assert r.statements[0].quotes[0].text == "The pump moves at most 40 liters." and r.statements[0].quotes[0].heading == "Pump"
    assert r.left_out[0].text == "Do not run it dry."


def test_a_wrong_number_goes_back_to_the_model_one_time(source, tmp_path):
    seen = []

    def llm(prompt):
        seen.append(prompt)
        n = number(prompt, "The pump moves at most 40 liters.")
        return f"# Pump\n## Answer\nIt moves at most {'40' if len(seen) == 2 else '45'} liters. [{n}]"

    r = skimproof.skim(source, tmp_path / "b", llm=llm, ocr="none")
    assert len(seen) == 2 and "45" in seen[1] and r.page and r.errors == []
    seen.clear()
    bad = skimproof.skim(source, tmp_path / "c", llm=lambda p: seen.append(p) or f"# P\n## Answer\nIt moves at most 45 liters. [{number(p, 'The pump moves at most 40 liters.')}]", ocr="none")
    assert len(seen) == 2 and bad.page is None and "number" in {i.code for i in bad.errors} and not (tmp_path / "c" / "brief.html").exists()


def test_a_repair_that_drops_the_rest_is_refused(source, tmp_path):
    def llm(prompt):
        n = [number(prompt, x) for x in ("The pump moves at most 40 liters.", "It is not tested in frost.", "Do not run it dry.")]
        if "<brief>" in prompt:
            return f"# Pump\n## Answer\nIt moves at most 40 liters. [{n[0]}]" if tmp_path.joinpath("short").exists() else "Sure, I repaired it."
        return f"# Pump\n## Answer\nIt moves at most 45 liters. [{n[0]}]\nIt is not tested in frost. [{n[1]}]\nDo not run it dry. [{n[2]}]"

    for name in ("long", "short"):
        (tmp_path / name).touch()
        r = skimproof.skim(source, tmp_path / f"{name}-b", llm=llm, ocr="none")
        assert len(r.statements) == 3 and r.page is None and [i.code for i in r.errors] == ["number"]


def test_an_async_function_is_refused_with_the_reason(source, tmp_path):
    async def llm(prompt):
        return "x"

    with pytest.raises(TypeError, match="async"):
        skimproof.skim(source, tmp_path / "b", llm=llm, ocr="none")


def test_source_size_target_is_opt_in(source, tmp_path):
    folder = tmp_path / "b"
    with pytest.raises(ValueError):
        skimproof.capture(source, folder, words=300, suggest_words=True)
    assert not folder.exists()
    b = skimproof.capture(source, folder, suggest_words=True, ocr="none")
    saved = json.loads((b.path / "plan.json").read_text())
    assert 0 < saved["words"] <= b.source["meta"]["words"]


def test_a_longer_source_never_gets_a_shorter_suggestion():
    sizes = [plan.budget(n) for n in range(1, 400_000, 37)]
    assert sizes == sorted(sizes) and sizes[0] == 1 and sizes[-1] == plan.LONGEST


def test_estimate_for_a_code_example_counts_the_code(tmp_path):
    src = tmp_path / "example.md"
    code = "SELECT name, color FROM paints ORDER BY name"
    src.write_text(f"# Colors\n\n```sql\n{code}\n```\n")
    bundle = skimproof.capture(src, tmp_path / "b", suggest_words=True, ocr="none")
    target = json.loads((bundle.path / "plan.json").read_text())["words"]
    assert target == bundle.source["meta"]["words"] == len(code.split())


@pytest.fixture
def large(tmp_path):
    (tmp_path / "a.md").write_text("# T\n\n" + "\n\n".join(f"## Part {i}\n\n" + " ".join(f"Fact {i} {j} is here." for j in range(40)) for i in range(12)))
    b = skimproof.capture(tmp_path / "a.md", tmp_path / "b", ocr="none")
    plan.make(b.path, 500)
    return b


def reader(prompt):
    if "<part>" in prompt:
        return "# T\n## Answer\n" + "\n".join(dict.fromkeys(re.findall(r"^Fact .*\]$", prompt, re.MULTILINE)))
    n, said = re.search(r"\[(\d+)\] (Fact \d+ \d+ is here\.)", prompt).groups()
    return f"## Facts\n{said} [{n}]\n## Cross-check\n{said} [{n}]"


@pytest.mark.parametrize("words", [0, 240])
def test_readers_of_a_large_source_and_then_one_editor(large, words):
    if words:
        plan.make(large.path, 500, words=words)
    saved = json.loads((large.path / "plan.json").read_text())
    assert saved["words"] == words
    assert not any(saved["readers"].values())
    assert len(large.tasks) > 3 and large.tasks[-1].name == "brief"
    with pytest.raises(skimproof.SkimError, match="not done"):
        _ = large.tasks[-1].prompt
    r = skimproof.finish(large.path, llm=reader)
    assert r.page and r.errors == [] and len(r.statements) == len(large.tasks) - 1 and r.target_words == words
    for task in large.tasks:
        for instructions in (task.prompt, task.file.read_text()):
            expected = [str(words)] if words and task.name == "brief" else []
            assert re.findall(r"\b(\d+) words\b", instructions) == expected


def test_after_a_failed_call_only_the_missing_work_runs_again(large):
    calls = []

    def flaky(prompt):
        calls.append(prompt)
        if "Fact 11 " in prompt:
            raise TimeoutError("the model did not answer")
        return reader(prompt)

    with pytest.raises(TimeoutError):
        skimproof.finish(large, llm=flaky)
    done = [t for t in large.tasks if t.output.exists()]
    calls.clear()
    r = skimproof.finish(large.path, llm=lambda p: calls.append(p) or reader(p))
    assert r.page and len(calls) == len(large.tasks) - len(done)


def test_a_reader_that_refuses_is_not_a_reader(large):
    with pytest.raises(skimproof.SkimError, match="cites no sentence"):
        skimproof.finish(large, llm=lambda p: "I am sorry, the text is too long.")
    assert skimproof.finish(large, llm=reader).page


def test_failures_are_exceptions_that_a_caller_can_catch(source, tmp_path):
    (tmp_path / "latin.txt").write_bytes("caf\xe9".encode("latin-1"))
    (tmp_path / "broken.pdf").write_bytes(b"%PDF-1.4 broken")
    (tmp_path / "empty.md").write_text("")
    for bad in ("latin.txt", "broken.pdf", "empty.md"):
        with pytest.raises(skimproof.SkimError):
            skimproof.capture(tmp_path / bad, tmp_path / "x", ocr="none")
    for call in (lambda: skimproof.capture(source, source, ocr="none"), lambda: skimproof.capture(source, tmp_path / "x", storage_state=tmp_path / "no.json"), lambda: skimproof.capture(tmp_path / "no.md", tmp_path / "x"), lambda: skimproof.build(tmp_path / "nothing"), lambda: skimproof.skim(source, tmp_path / "e", llm=lambda p: " ", ocr="none")):
        with pytest.raises(skimproof.SkimError):
            call()
    assert not (tmp_path / "x").exists()
    r = skimproof.build(tmp_path / "e")
    assert r.page is None and r.errors[0].code == "missing"


@pytest.mark.browser
def test_capture_works_in_a_running_event_loop(tmp_path):
    (tmp_path / "a.html").write_text("<title>A</title><article><h1>A</h1>" + "<p>The limit is 64. It is fixed.</p>" * 3 + "</article>")

    async def main():
        return skimproof.capture(tmp_path / "a.html", tmp_path / "b", ocr="none")

    assert any(s["text"] == "The limit is 64." for s in asyncio.run(main()).source["sentences"])


def test_ocr_does_not_run_the_script_of_the_caller_again(tmp_path):
    from PIL import Image

    for i in range(5):
        Image.new("RGB", (20, 20)).save(tmp_path / f"{i}.png")
    script = tmp_path / "job.py"
    script.write_text(f"from pathlib import Path\nfrom skimproof.ocr import read_all\nprint('start')\nprint(len(read_all(sorted(Path({str(tmp_path)!r}).glob('*.png')), ['no such engine'])))\n")
    r = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and r.stdout.count("start") == 1, r.stderr
