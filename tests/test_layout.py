"""Manual pages, RFCs, and PDF pages have only layout. It must become text that a brief can cite, and lose no word."""

import re

from skimproof.layout import pdf_blocks, reflow, unwrap
from skimproof.text import Block

MAN = """
       The ring is shared between the kernel and the applica‐
       tion, so a request needs no copy where possible.  It is a stream-
       oriented interface, and this text is long enough to be prose.

       •      You add an entry to the tail of the queue.  The kernel
              reads it off the head.

       •      The kernel adds a completion.

   Submission queue polling
       With polling enabled, a kernel thread reads the queue, and there
       is no need for a system call:

           struct entry {
                   int  opcode;
                   int  fd;
           };

       RING_POLL
              The kernel thread sleeps after the idle time that you set
              when you made the ring.
"""


def words(t):
    return re.findall(r"\w+", t)


def test_a_manual_page_becomes_paragraphs_lists_headings_and_code():
    got = reflow(MAN)
    assert [(b.kind) for b in got] == ["para", "item", "item", "heading", "para", "code", "item"]
    assert "the application, so" in got[0].text and "stream-oriented" in got[0].text
    assert got[1].text == "You add an entry to the tail of the queue. The kernel reads it off the head."
    assert got[3].text == "Submission queue polling" and got[5].text.splitlines()[1] == "        int  opcode;"
    assert got[6].text.startswith("RING_POLL The kernel thread sleeps")


def test_code_stays_code():
    code = "int main(void) {\n    /* the comment is a sentence, and it has many words in it */\n    int fd = open(path, O_RDONLY);\n    if (fd < 0)\n        return 1;\n\n    read(fd, buf, sizeof(buf));\n    close(fd);\n    return 0;\n}\n"
    assert reflow(code) is None
    assert unwrap([Block("code", MAN, lang="text")])[0].kind == "code"  # an author who names a language means code
    assert reflow("$ make\n$ ./run --fast --with many more words here so that it is not too short to be looked at at all\n") is None


def test_an_rfc_loses_its_page_marks_only():
    text = "\n".join([
        "   The client MUST send the token in each request, and the server", "   MUST refuse a request that has no token in its first frame.", "", "Doe                          Standards Track                  [Page 3]", "\f",
        "RFC 9999                      Tokens                      March 2026", "", "   A server that receives an old token answers with an error, and the", "   client asks for a new one before it sends the request again."])
    got = reflow(text)
    assert [b.kind for b in got] == ["para", "para"] and not any("Page 3" in b.text or "RFC 9999" in b.text for b in got)


PAGES = [
    "A short title line\n1.0 Introduction\nThis line of the first page is long enough to be a whole line of the paragraph,\nand the paragraph goes on in the next line of the page until it is done there.\nShort end.\nThe struct looks like this:\nstruct cqe {\n   __u64 user_data;\n   __s32 res;\n};\nThe text after the code is also long enough to be a line of a paragraph, and it\n1\n",
    "continues on the next page with the rest of the sentence that was cut by the page.\n4.2 COMMUNICATION CHANNEL\nThe ring has a head and a tail, and each side moves one of them as it goes along.\n2\n",
]


def test_pdf_pages_become_sections_paragraphs_and_code():
    got = pdf_blocks(PAGES)
    assert [b.text for b in got if b.kind == "heading"] == ["1.0 Introduction", "4.2 COMMUNICATION CHANNEL"]
    code = next(b for b in got if b.kind == "code")
    assert code.text.splitlines() == ["struct cqe {", "   __u64 user_data;", "   __s32 res;", "};"] and code.page == 1
    joined = next(b for b in got if "continues on the next page" in b.text)
    assert joined.text.startswith("The text after the code") and joined.page == 1
    lost = set(words(" ".join(PAGES))) - set(words(" ".join(b.text for b in got)))
    assert lost <= {"1", "2"}


def test_a_pdf_link_opens_the_page(tmp_path):
    from skimproof.bundle import build
    from skimproof.render import _Source

    src = build({"title": "T", "url": "https://x.example/a.pdf", "path": "", "kind": "pdf", "lang": "en"}, pdf_blocks(PAGES), [])
    s = next(x for x in src["sentences"] if x["text"].startswith("The ring has"))
    assert 'href="https://x.example/a.pdf#page=2"' in _Source(src).link(s["id"]) and "page 2" in _Source(src).link(s["id"])


def test_a_comment_that_is_never_closed_does_not_take_the_rest():
    page = "The offsets are in this struct, and the application reads them after the setup call:\nstruct offsets {\n   __u32 head; /* offset of head */\n   __u32 array; /* index array /\n};\n" + "The text after the struct is prose again, and it is as long as a line of a paragraph.\n" * 14
    got = pdf_blocks([page])
    code = [b for b in got if b.kind == "code"]
    assert len(code) == 1 and code[0].text.splitlines()[-1] == "};"


def test_a_comment_over_several_lines_stays_in_its_code():
    code = "/*\n * The kernel maps both rings in one call, since version five point four,\n * so a second call is needed only for an older kernel.\n */\nptr = mmap(0, size, PROT_READ, MAP_SHARED, fd, 0);\nif (ptr == MAP_FAILED)\n        return 1;\n"
    got = reflow("The example needs two calls, and the text before the code is long enough to be a paragraph of prose.\n\n" + code)
    assert [b.kind for b in got] == ["para", "code"] and "older kernel" in got[1].text


TOPICS = "Sets Logic Rings Clocks Queues Caches Memory Steps Fairness Time Modules Proofs Types Records Tuples Strings Graphs Values States Traces".split()


def book():
    body = "A line of the body that is long enough to be a whole line of a paragraph in this book.\n" * 12
    pages = ["Contents\n" + "\n".join(f"{c}.{n} A section of it . . . . . {c * 10 + n}" for c in (1, 2) for n in range(1, 7))]
    pages += ["75 Arlington Street, Suite 300\n" + body]
    for c in (1, 2):
        pages.append(f"Chapter {c}\nA Title: With\nTwo Lines\n" + body + f"{c * 10}\n")
        for n in range(1, 11):
            p = c * 10 + n
            head = f"{p} CHAPTER {c}. A TITLE\n" if p % 2 == 0 else f"{c}.{n}. A RUNNING TITLE {p}\n"
            pages.append(head + f"{c}.{n} A Section on {TOPICS[n + 10 * (c - 1) - 1]}\n" + body + ("The speci\ufffefication is here, and the specification is real\ufffetime, as a real-time system is.\n" + body if n == 3 else ""))
    pages += ["Index\n" + "\n".join(f"term {i}, {i}, {i + 3}" for i in range(30))]
    return pages


def test_a_book_has_chapters_and_sections_and_no_running_titles():
    got = pdf_blocks(book())
    heads = [b.text for b in got if b.kind == "heading"]
    assert [h for h in heads if h.startswith("Chapter")] == ["Chapter 1 A Title: With Two Lines", "Chapter 2 A Title: With Two Lines"]
    assert "1.3 A Section on Rings" in heads and "2.10 A Section on Traces" in heads
    assert not any("RUNNING" in b.text or "CHAPTER" in b.text for b in got if b.kind != "nav")
    assert not any(h.startswith("75 Arlington") for h in heads)
    assert [b.page for b in got if b.kind == "nav"] == [1, len(book())]
    text = " ".join(b.text for b in got)
    assert "The specification is here, and the specification is real-time" in text


def test_a_list_of_contents_is_not_in_the_reading_copy():
    from skimproof.bundle import build, to_read

    src = build({"title": "B", "url": "", "path": "b.pdf", "kind": "pdf", "lang": "en"}, pdf_blocks(book()), [])
    assert "term 7, 7, 10" not in to_read(src) and "left out" in to_read(src)
    assert src["meta"]["words"] < sum(len(s["text"].split()) for s in src["sentences"])


def test_a_figure_of_a_pdf_is_cut_out_of_its_page():
    from skimproof.layout import figure_band

    class Page:
        """Lines as (top, bottom, left, right, text), one character box for each."""

        def __init__(self, lines):
            self.text = "\n".join(x[4] for x in lines)
            self.boxes = [b for x in lines for b in [(x[2], x[1], x[3], x[0])] * len(x[4]) + [(0, 0, 0, 0)]]

        def count_chars(self):
            return len(self.text)

        def get_text_range(self, a, n):
            return self.text

        def get_charbox(self, i):
            return self.boxes[i]

    body = "A line of body text that goes over the whole width of the page here"
    page = Page([(780, 770, 70, 500, "30 CHAPTER 3. A TITLE"), (700, 690, 70, 200, "EXTENDS Naturals"), (680, 670, 70, 240, "Next == A or B"),
                 (650, 640, 120, 420, "Figure 3.2: Our second specification"), (638, 628, 120, 300, "of an interface."), (600, 590, 70, 500, body), (588, 578, 70, 500, body)])
    top, low = figure_band(page, "Figure 3.2: Our second specification", 842)
    assert 700 < top < 770 and 600 < low < 628
    assert figure_band(page, "Figure 9.9: Not here at all", 842) is None
