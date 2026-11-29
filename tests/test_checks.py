"""Each case is an error that a brief can contain. The check must report it."""

import copy

import pytest

from skimproof.checks import calc, check_brief, check_ledger, parse_brief

SRC = {
    "meta": {"words": 60},
    "figures": [{"id": "f01", "after": "s0003", "layers": {"caption": "Delay by zone", "svg": ["Outer 96", "Inner 22"]}, "figure_only_numbers": ["22", "96"]}],
    "sentences": [
        {"id": "s0001", "kind": "para", "block": 0, "text": "Median delay fell from 48 to 9 minutes."},
        {"id": "s0002", "kind": "para", "block": 0, "text": "Delivery rose to at least 93% in every week."},
        {"id": "s0003", "kind": "para", "block": 1, "text": "The trial covers a single harbor, and we have not tested storm surge."},
        {"id": "s0004", "kind": "para", "block": 2, "text": "Subscribe to our list."},
        {"id": "s0005", "kind": "para", "block": 3, "text": "We do not recommend it for safety alerts."},
    ],
}
LEDGER = {
    "budget_words": 80,
    "units": [
        {"id": "u01", "tier": "must", "type": "claim", "text": "Median delay fell from 48 to 9 minutes.", "anchors": [{"s": "s0001", "quote": "Median delay fell from 48 to 9 minutes."}]},
        {"id": "u02", "tier": "must", "type": "evidence", "text": "Delivery rose to at least 93%.", "anchors": [{"s": "s0002", "quote": "Delivery rose to at least 93% in every week."}], "supports": ["u01"]},
        {"id": "u03", "tier": "must", "type": "caveat", "text": "One harbor. Storm surge is not tested.", "anchors": [{"s": "s0003", "quote": "The trial covers a single harbor, and we have not tested storm surge."}], "limits": ["u01"]},
        {"id": "u04", "tier": "should", "type": "evidence", "text": "The outer zone had 96.", "anchors": [{"fig": "f01", "layer": "svg", "quote": "Outer 96"}], "supports": ["u01"], "shows": ["f01"]},
        {"id": "u05", "tier": "must", "type": "caveat", "text": "Not for safety alerts.", "anchors": [{"s": "s0005", "quote": "We do not recommend it for safety alerts."}], "limits": ["u01"]},
        {"id": "u06", "tier": "could", "type": "derived", "text": "Delay fell by 81%.", "derived": {"expr": "(48-9)/48", "value": "81%"}, "anchors": [{"s": "s0001", "quote": "Median delay fell from 48 to 9 minutes."}]},
    ],
    "writeoffs": [{"ids": ["s0004"], "reason": "boilerplate"}],
    "figures": [{"id": "f01", "role": "evidence", "use": "inline", "reason": "only source of zone values", "links": ["u04"]}],
}
BRIEF = """# T
## Answer
Median delay fell from 48 to 9 minutes. [u01]
The trial used a single harbor, and storm surge is not tested. [u03]
It is not recommended for safety alerts. [u05]
## Evidence
Delivery rose to at least 93% in every week. [u02]
The outer zone started at 96. [u04]
![Outer is the slowest zone](f01)
Delay fell by 81%. [u06]
"""


BLIND = {"f01": "Two bars."}


def errors(ledger=LEDGER, brief=BRIEF, blind=BLIND):
    got = check_ledger(ledger, SRC, blind) + check_brief(parse_brief(brief), ledger, SRC)
    return {i.code for i in got if i.level == "error"}


def test_valid_bundle_has_no_errors():
    assert errors() == set()


@pytest.mark.parametrize(
    ("old", "new", "code"),
    [
        ("48 to 9 minutes. [u01]", "48 to 7 minutes. [u01]", "number"),
        ("at least 93%", "93%", "hedge"),
        ("It is not recommended for safety alerts. [u05]\n", "", "dropped-must"),
        ("96. [u04]", "96.", "uncited"),
        ("[u04]", "[u99]", "unknown-unit"),
        ("![Outer is the slowest zone](f01)\n", "", "figure"),
        ("81%. [u06]", "85%. [u06]", "number"),
    ],
)
def test_brief_errors(old, new, code):
    assert old in BRIEF
    assert code in errors(brief=BRIEF.replace(old, new))


@pytest.mark.parametrize(
    ("edit", "code"),
    [
        (lambda L: L["units"][0]["anchors"][0].update(quote="Median delay fell from 48 to 8 minutes."), "anchor"),
        (lambda L: L["units"][3]["anchors"][0].update(quote="Outer 69"), "anchor"),
        (lambda L: L["writeoffs"].clear(), "unaccounted"),
        (lambda L: L["figures"].clear(), "unaccounted-figure"),
        (lambda L: L["units"][2].pop("limits"), "caveat-target"),
        (lambda L: L["units"][5]["derived"].update(value="90%"), "derived"),
        (lambda L: L["units"][3]["anchors"].__setitem__(0, {"fig": "f01", "layer": "vision", "reading": "estimated", "quote": "Inner 22"}), "estimated-value"),
    ],
)
def test_ledger_errors(edit, code):
    ledger = copy.deepcopy(LEDGER)
    edit(ledger)
    assert code in errors(ledger=ledger)


def test_figure_needs_a_blind_reading():
    assert "figure-reading" in errors(blind={})


def test_code_counts_toward_the_budget():
    long_code = BRIEF + "```sh [u01]\n" + "word " * 80 + "\n```\n"
    assert "budget" in {i.code for i in check_brief(parse_brief(long_code), LEDGER, SRC)}


def test_recall_answer_is_checked_and_pointer_is_not_verified():
    brief = parse_brief(BRIEF + "## Read the source for\nThe method needs the full text. [u01]\n## Check yourself\n- How far? => To 7 minutes. [u01]\n")
    assert [b["kind"] for b in brief if b["section" if b["kind"] != "heading" else "text"] in ("Read the source for", "Check yourself") and b["kind"] != "heading"] == ["pointer", "recall"]
    assert "number" in {i.code for i in check_brief(brief, LEDGER, SRC)}


def test_sentence_accounting_catches_a_caveat_in_a_shared_block():
    """Two sentences share block 0. A unit on one of them must not cover the other."""
    ledger = copy.deepcopy(LEDGER)
    del ledger["units"][1]
    got = {(i.code, i.where) for i in check_ledger(ledger, SRC)}
    assert ("unaccounted", "s0002") in got


def test_code_example_must_be_verbatim():
    src = {**SRC, "sentences": [*SRC["sentences"], {"id": "s0006", "kind": "code", "block": 4, "text": "run --zone outer\nstop"}]}
    ledger = copy.deepcopy(LEDGER)
    ledger["units"].append({"id": "u07", "tier": "could", "type": "action", "text": "Run it.", "anchors": [{"s": "s0006", "quote": "run --zone outer"}]})
    for code, bad in (("run --zone outer", False), ("run --zone inner", True)):
        got = check_brief(parse_brief(BRIEF + f"```sh [u07]\n{code}\n```\n"), ledger, src)
        assert any(i.code == "code" for i in got) is bad


def test_calc_rejects_code():
    with pytest.raises(ValueError):
        calc("__import__('os').getcwd()")


def test_todo_ranks_limits_first(tmp_path):
    import json

    from skimproof.checks import todo

    (tmp_path / "source.json").write_text(json.dumps(SRC))
    (tmp_path / "ledger.json").write_text(json.dumps({"units": []}))
    rows = todo(tmp_path)
    assert rows[0][1] in ("s0003", "s0005")
    assert [r[1] for r in rows][-1] == "s0004"


def test_hedges_match_whole_words_and_plus_signs():
    from skimproof.checks import _has

    assert _has("partial", "replicas of the store") == ""
    assert _has("lower bound", "needs 0.167+ of it") == "+"
    assert "hedge" not in errors(brief=BRIEF.replace("at least 93%", "93%+"))


def test_title_is_not_a_section():
    got = parse_brief("# A title\n## Answer\nX. [u01]\n")
    assert [b["kind"] for b in got] == ["heading", "sentence"] and got[0]["text"] == "Answer"


def test_bold_and_code_are_layout():
    marked = BRIEF.replace("48 to 9 minutes", "**48 to 9** `minutes`")
    assert errors(brief=marked) == set()
    assert [b["text"] for b in parse_brief(marked)] == [b["text"] for b in parse_brief(BRIEF)]


def test_too_much_bold_is_a_warning():
    loud = BRIEF.replace("Median delay fell from 48 to 9 minutes.", "**Median delay fell from 48 to 9 minutes.**").replace("It is not recommended for safety alerts.", "**It is not recommended for safety alerts.**")
    assert "emphasis" in {i.code for i in check_brief(parse_brief(loud), LEDGER, SRC)}


def test_conflict_needs_both_places():
    ledger = copy.deepcopy(LEDGER)
    ledger["units"].append({"id": "u08", "tier": "could", "type": "conflict", "text": "They disagree.", "anchors": [{"s": "s0001", "quote": "Median delay fell from 48 to 9 minutes."}]})
    assert "conflict-anchors" in errors(ledger=ledger)


def test_a_sentence_is_used_or_left_out_not_both():
    ledger = copy.deepcopy(LEDGER)
    ledger["writeoffs"].append({"ids": ["s0001"], "reason": "detail"})
    assert "double-booked" in errors(ledger=ledger)


def test_numbered_bullets_are_not_numbers():
    assert parse_brief("## A\n1. First point. [u01]\n")[-1]["text"] == "First point."


def test_unbalanced_bold_is_a_warning():
    stray = BRIEF.replace("48 to 9 minutes", "48 to 9** minutes")
    assert any("no partner" in str(i) for i in check_brief(parse_brief(stray), LEDGER, SRC))


def test_topics_tables_and_lists_are_statements():
    b = parse_brief("# T\n## Answer\nX. [u01]\n## Kernels\n### Host\n| Kernel | Until |\n|---|---|\n| `6.1\\|x` | 2025 | [u02]\n| 6.18 | 2028 | [u02 u03] |\n- One item. [u01]\n")
    rows = [x for x in b if x.get("cells")]
    assert [r["text"] for r in rows] == ["Kernel: 6.1|x; Until: 2025", "Kernel: 6.18; Until: 2028"]
    assert [r["cites"] for r in rows] == [["u02"], ["u02", "u03"]] and rows[0]["topic"] == "Host" and rows[0]["section"] == "Kernels"
    assert [x["level"] for x in b if x["kind"] == "heading"] == [2, 2, 3]
    assert b[-1]["bullet"] and b[-1]["text"] == "One item."
