from pathlib import Path

import pytest

from skimproof.bundle import SkimError
from skimproof.ingest import ingest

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
    from skimproof.ingest import _choose

    prose = "# T\n\n" + "This sentence is prose that a brief can cite. " * 20
    fenced = "# file.md\n\n```markdown\n" + prose + "\n```\n"
    assert _choose({"generic": prose, "site": fenced, "name": "GitHub"}, [])[0] == prose
    assert _choose({"generic": prose, "site": prose + "More.", "name": "X"}, [])[0] == prose + "More."


def test_an_error_page_never_becomes_a_document(tmp_path):
    import http.server
    import threading

    import pytest

    from skimproof.ingest import ingest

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
        with pytest.raises(SkimError, match="HTTP 404"):
            ingest(f"http://127.0.0.1:{server.server_port}/page", tmp_path / "b", run_ocr=False)
    finally:
        server.shutdown()


def test_remote_markdown_is_read_without_a_browser(tmp_path, monkeypatch):
    import http.server
    import threading

    from skimproof import ingest as module

    class Files(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"# Notes\n\nThe limit is 64.\n")

        def log_message(self, *a):
            pass

    monkeypatch.setattr(module._Shared, "get", lambda self: (_ for _ in ()).throw(AssertionError("no browser is needed")))
    server = http.server.HTTPServer(("127.0.0.1", 0), Files)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        src = module.ingest(f"http://127.0.0.1:{server.server_port}/notes.md", tmp_path / "b", run_ocr=False)
    finally:
        server.shutdown()
    assert src["meta"]["title"] == "Notes" and src["meta"]["url"].endswith("/notes.md") and src["sentences"][-1]["text"] == "The limit is 64."


def test_a_scanned_pdf_is_read_with_ocr(tmp_path):
    import pytest
    from PIL import Image, ImageDraw, ImageFont

    from skimproof import ocr
    from skimproof.ingest import ingest

    pages = []
    for lines in (["The ring has a head and a tail,", "and each side moves one of them."], ["The limit of this queue is 4096", "entries in each ring."]):
        im = Image.new("RGB", (1240, 1754), "white")
        draw = ImageDraw.Draw(im)
        for i, line in enumerate(lines):
            draw.text((120, 200 + 70 * i), line, fill="black", font=ImageFont.load_default(44))
        pages.append(im)
    pages[0].save(tmp_path / "scan.pdf", save_all=True, append_images=pages[1:])
    with pytest.raises(SkimError, match="2 pages are images"):
        ingest(str(tmp_path / "scan.pdf"), tmp_path / "none", run_ocr=False)
    if not ocr.available():
        pytest.skip("no OCR engine")
    src = ingest(str(tmp_path / "scan.pdf"), tmp_path / "b")
    text = " ".join(s["text"] for s in src["sentences"])
    assert "The ring has a head and a tail, and each side moves one of them." in text and "4096" in text
    assert src["meta"]["unread_pages"] == 0 and "OCR for 2 of 2 pages" in src["meta"]["extractor"] and not src["figures"]


@pytest.mark.browser
def test_images_of_one_image_server_are_not_duplicates(tmp_path):
    import io
    import urllib.parse

    from PIL import Image

    def png(color):
        b = io.BytesIO()
        Image.new("RGB", (640, 360), color).save(b, "PNG")
        return b.getvalue()

    import http.server
    import threading

    class Server(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            body, kind = (png(q["url"][0]), "image/png") if self.path.startswith("/_next/image") else (PAGE.encode(), "text/html")
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    text = "<p>" + "This is a sentence of the article that is long enough to be prose. " * 4 + "</p>"
    img = lambda c, w: f'<img src="/_next/image?url={c}&w={w}&q=75" alt="{c}" width="640" height="360">'  # noqa: E731
    PAGE = f"<html><body><article><h1>T</h1>{text}{img('red', 640)}{text.replace('a sentence', 'one sentence')}{img('blue', 640)}{img('red', 1080)}</article></body></html>"
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        src = ingest(f"http://127.0.0.1:{server.server_port}/post", tmp_path / "b", run_ocr=False)
    finally:
        server.shutdown()
    assert [f["layers"]["alt"] for f in src["figures"]] == ["red", "blue"] and src["meta"]["skipped_visuals"]["duplicate"] == 1


@pytest.mark.browser
def test_math_keeps_its_tex_and_player_controls_go_away(tmp_path):
    katex = '<span class="katex"><span class="katex-mathml"><math><semantics><mrow><mi>n</mi></mrow><annotation encoding="application/x-tex">n_{\\text{experts}} \\ge 2</annotation></semantics></math></span><span class="katex-html" aria-hidden="true">n experts</span></span>'
    text = "This is a sentence of the article that is long enough to be prose. " * 4
    (tmp_path / "a.html").write_text(
        f"<html><body><article><h1>T</h1><p>{text}</p><p>The number is {katex} for each rank.</p><table><tr><th>Model</th><th>{katex}</th></tr><tr><td>A</td><td>384</td></tr></table>"
        f"<div><button>Pause</button><button>Next</button></div><p>{text}</p></article></body></html>")
    src = ingest(str(tmp_path / "a.html"), tmp_path / "b", run_ocr=False)
    texts = [s["text"] for s in src["sentences"]]
    assert any(t == "The number is n_{\\text{experts}} \\ge 2 for each rank." for t in texts)
    assert any("n_{\\text{experts}} \\ge 2: 384" in t for t in texts) and not any("Pause" in t for t in texts)


@pytest.mark.browser
def test_math_that_is_only_drawn_is_rebuilt_from_its_layout(tmp_path):
    v = lambda top, t: f'<span style="top:{top}em"><span class="pstrut"></span><span class="mord">{t}</span></span>'  # noqa: E731
    vlist = lambda *x: f'<span class="vlist-t"><span class="vlist-r"><span class="vlist">{"".join(x)}</span><span class="vlist-s">\u200b</span></span></span>'  # noqa: E731
    frac = f'<span class="mord"><span class="mfrac">{vlist(v(-2.3, "128C"), v(-3.2, ""), v(-3.7, "BH"))}</span></span>'
    sup, low = f'<span class="msupsub">{vlist(v(-3.06, "2"))}</span>', f'<span class="msupsub">{vlist(v(-2.55, "max"))}</span>'
    k = lambda inner: f'<span class="katex"><span class="katex-html" aria-hidden="true"><span class="base"><span class="strut"></span>{inner}</span></span></span>'  # noqa: E731
    sp = '<span class="mspace" style="margin-right:0.2778em"></span>'
    text = "This is a sentence of the article that is long enough to be prose. " * 4
    (tmp_path / "a.html").write_text(f"<html><body><article><h1>T</h1><p>{text}</p><p>We need {k(frac + sp + '≥' + sp + '2')} and {k('x' + sup)} for {k('C' + low)}.</p><p>{text}</p></article></body></html>")
    src = ingest(str(tmp_path / "a.html"), tmp_path / "b", run_ocr=False)
    assert any(s["text"] == "We need BH/128C ≥ 2 and x^2 for C_max." for s in src["sentences"])
