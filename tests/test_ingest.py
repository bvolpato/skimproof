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


def test_an_error_page_never_becomes_a_document(tmp_path):
    import http.server
    import threading

    import pytest

    from skimproof.capture import ingest

    class Down(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(404)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<h1>Unicorn!</h1><p>We are having a really bad day. This is not the document that you asked for.</p>")

        def log_message(self, *a):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Down)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with pytest.raises(SystemExit, match="HTTP 404"):
            ingest(f"http://127.0.0.1:{server.server_port}/page", tmp_path / "b", run_ocr=False)
    finally:
        server.shutdown()


def test_remote_markdown_is_read_without_a_browser(tmp_path, monkeypatch):
    import http.server
    import threading

    from skimproof import capture

    class Files(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"# Notes\n\nThe limit is 64.\n")

        def log_message(self, *a):
            pass

    monkeypatch.setattr(capture._Shared, "get", lambda self: (_ for _ in ()).throw(AssertionError("no browser is needed")))
    server = http.server.HTTPServer(("127.0.0.1", 0), Files)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        src = capture.ingest(f"http://127.0.0.1:{server.server_port}/notes.md", tmp_path / "b", run_ocr=False)
    finally:
        server.shutdown()
    assert src["meta"]["title"] == "Notes" and src["meta"]["url"].endswith("/notes.md") and src["sentences"][-1]["text"] == "The limit is 64."
