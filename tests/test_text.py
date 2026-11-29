from skimproof.text import parse_markdown, split_sentences


def test_split_keeps_abbreviations_decimals_and_numbered_captions():
    text = "Delay fell to 9.5 ms, e.g. at night. Figure 1. Delay by zone. It works (see Sec. 2)! Does it scale? Yes."
    assert split_sentences(text) == [
        "Delay fell to 9.5 ms, e.g. at night.",
        "Figure 1. Delay by zone.",
        "It works (see Sec. 2)!",
        "Does it scale?",
        "Yes.",
    ]


def test_parse_keeps_code_tables_and_image_order():
    md = "# T\n\nA `x` b ![alt](a.png)\n\n```py\nx = 1\n```\n\n| k | v |\n|---|---|\n| a | 1 |\n\n- one. Two."
    kinds = [(b.kind, b.text) for b in parse_markdown(md)]
    assert kinds == [("heading", "T"), ("para", "A x b"), ("code", "x = 1"), ("row", "k: a | v: 1"), ("item", "one. Two.")]
    assert parse_markdown(md)[1].figures == ["a.png\x00alt"]
