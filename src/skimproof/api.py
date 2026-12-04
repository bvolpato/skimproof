"""skimproof from Python. It never calls a model: your code gives a function that does, or hands the tasks to its own agents."""

from __future__ import annotations

import asyncio
import inspect
import re
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote, urlparse

from . import codeplan, plan
from .bundle import SkimError, load
from .checks import Issue, brief_words, load_brief, run, todo
from .codemap import is_repo, open_code
from .ingest import ingest
from .render import render
from .verify import write_code_check, write_sheets

# What a second reader found does not stop the page. The page shows it.
JUDGED = {"unverified", "unsupported", "scope", "verdict", "refuted"}


@dataclass(frozen=True)
class Task:
    """One piece of work for a model. An agent with file tools follows `file`. Any other model answers `prompt`, and `save` writes the reply."""

    bundle: Path
    name: str  # "01", "02", ... for a reader of one part, and "brief" for the task that writes the brief

    @property
    def file(self) -> Path:
        return self.bundle / {"brief": "task.md", "outline": "outline.task.md" if (self.bundle / "outline.task.md").exists() else "task.md"}.get(self.name, f"parts/{self.name}.task.md")

    @property
    def output(self) -> Path:
        return self.bundle / {"brief": "brief.md", "outline": "outline.json"}.get(self.name, f"parts/{self.name}.brief.md")

    @property
    def prompt(self) -> str:
        return codeplan.prompt(self.bundle, self.name) if is_repo(self.bundle) else plan.prompt(self.bundle, "" if self.name == "brief" else self.name)

    def save(self, reply: str) -> Path:
        text = reply.strip()
        # A model can put the whole reply in a fence.
        if m := re.fullmatch(r"```(?:markdown|md)?[ \t]*\n(\s*#.*?)\n```", text, re.DOTALL):
            text = m[1].strip()
        if not text:
            raise SkimError(f"The model gave an empty reply for {self.output}.")
        new = self.output.with_suffix(".new")
        new.write_text(text + "\n", encoding="utf-8")
        if self.name == "outline":
            old = self.output.read_text(encoding="utf-8") if self.output.exists() else None
            new.replace(self.output)
            if bad := codeplan.check_outline(self.bundle, open_code(self.bundle)):
                self.output.unlink() if old is None else self.output.write_text(old, encoding="utf-8")
                raise SkimError("The outline is not complete:\n" + "\n".join(f"  {x}" for x in bad))
            if (self.bundle / "outline.task.md").exists():
                codeplan.trace(self.bundle)
            return self.output
        if self.name != "brief" and not plan.cites(new):
            new.unlink()
            raise SkimError(f"The reply for {self.output} cites no sentence: {text[:200]!r}")
        new.replace(self.output)
        return self.output

    @property
    def done(self) -> bool:
        return self.output.exists() if self.name in ("brief", "outline") else plan.cites(self.output)


class Bundle:
    """A folder that `capture` wrote."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path).expanduser()
        if not (self.path / "source.json").exists():
            raise SkimError(f"{self.path} is not a bundle, the folder that skimproof capture writes.")

    def __repr__(self) -> str:
        return f"Bundle({str(self.path)!r})"

    @property
    def source(self) -> dict:
        """What was captured: `meta`, `sentences`, and `figures`."""
        return load(self.path)

    @property
    def tasks(self) -> list[Task]:
        """The work for models. All tasks but the last can run at the same time. The last one writes the brief. A large repository has the task "outline" first, and it makes the tasks of the readers: look at this list again after it."""
        if not (self.path / "plan.json").exists():
            raise SkimError(f"{self.path} has no plan. An earlier version of skimproof made it, so capture again.")
        first = ["outline"] if is_repo(self.path) and not plan.readers(self.path) else []
        return [Task(self.path, n) for n in (*first, *plan.readers(self.path), "brief")]


@dataclass(frozen=True)
class Quote:
    """A source sentence that a statement cites, or lines of code. `text` is word for word. For code, `document` is the path, and `number` is the first line."""

    number: int
    text: str
    document: str = ""
    heading: str = ""


@dataclass(frozen=True)
class Statement:
    text: str
    kind: str  # "claim", "caveat" (Keep in mind), "conflict", "code", and the kinds of a full proof
    section: str
    topic: str
    line: int
    quotes: tuple[Quote, ...]


@dataclass
class Result:
    """What `build` found. `page` is None if an error stops the page."""

    bundle: Bundle
    page: Path | None = None
    issues: list[Issue] = field(default_factory=list)
    markdown: str = ""
    statements: list[Statement] = field(default_factory=list)
    left_out: list[Quote] = field(default_factory=list)  # all source sentences that no statement cites, the riskiest first
    source_words: int = 0
    brief_words: int = 0
    target_words: int = 0  # the words that the user wants, or 0

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.level != "error"]


def _quote(s: dict, names: dict, text: str = "") -> Quote:
    return Quote(int(s["id"][1:]), text or s["text"], names.get(s.get("doc", ""), ""), s.get("under", ""))


def _statements(brief: list[dict], L: dict, by: dict, names: dict) -> list[Statement]:
    units = {u["id"]: u for u in L["units"]}
    out = []
    for b in brief:
        mine = [units[c] for c in b.get("cites", []) if c in units]
        if b["kind"] not in ("sentence", "code") or b.get("draw"):
            continue
        quotes = {a.get("s") or (a["code"], a["a"]): _quote(by[a["s"]], names, a["quote"]) if a.get("s") else Quote(a["a"], a["quote"], a["code"]) for u in mine for a in u.get("anchors", []) if a.get("s") in by or a.get("code")}
        out.append(Statement(b["text"], "code" if b["kind"] == "code" else mine[0].get("type", "claim") if mine else "claim", b.get("section", ""), b.get("topic", ""), b["line"], tuple(quotes.values())))
    return out


def bundle_name(target: str) -> Path:
    u = urlparse(target)
    last = unquote(u.path if u.scheme in ("http", "https") else target).rstrip("/").rsplit("/", 1)[-1] or u.netloc
    stem = re.sub(r"\.(?:html?|md|markdown|txt|pdf)$", "", last, flags=re.IGNORECASE)
    return Path((re.sub(r"[^a-z0-9]+", "-", stem.lower()).strip("-") or "brief") + ".skim")


def capture(source: str | Path | Iterable[str | Path], out: str | Path | None = None, *, purpose: str = "", words: int = 0, suggest_words: bool = False, storage_state: str | Path | None = None, ocr: str = "fast", force: bool = False, docs: bool = False, snippets: bool = True, team: bool = False) -> Bundle:
    """Save the numbered sources and reading tasks without calling a model. The final brief has no length target unless you pass words=N or suggest_words=True. A repository (a folder of code, or the link of its home page) needs the extra "code". Pass docs=True to read only its documents, team=True for several readers, and snippets=False for a page without code."""
    targets = [str(x) for x in ([source] if isinstance(source, str | Path) else source)]
    if not targets:
        raise SkimError("There is nothing to capture.")
    if ocr not in ("fast", "both", "none"):
        raise ValueError('ocr is "fast", "both", or "none"')
    if words < 0:
        raise ValueError("words cannot be negative")
    if words and suggest_words:
        raise ValueError("Choose either words or suggest_words.")
    d = Path(out).expanduser() if out else bundle_name(targets[0])
    state = str(Path(storage_state).expanduser()) if storage_state else None
    _outside_loop(lambda: ingest(targets, d, run_ocr=ocr, storage_state=state, force=force, docs_only=docs, snippets=snippets))
    if is_repo(d):
        codeplan.make(d, words=words, purpose=purpose, team=team)
    else:
        plan.make(d, words=words, purpose=purpose, suggest_words=suggest_words)
    return Bundle(d)


def _outside_loop(work: Callable[[], object]) -> None:
    """The browser cannot start in a thread with a running event loop, for example in a notebook."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        work()
        return
    with ThreadPoolExecutor(1) as pool:
        pool.submit(work).result()


def build(bundle: Bundle | str | Path) -> Result:
    """Check the brief against its quotes, and write brief.html. No model runs."""
    b = bundle if isinstance(bundle, Bundle) else Bundle(bundle)
    src = b.source
    r = Result(b, issues=check(b.path), source_words=src["meta"]["words"], target_words=plan.target(b.path))
    page = b.path / "brief.html"
    if (b.path / "brief.md").exists() and not any(i.code == "json" for i in r.issues):
        by, names = {s["id"]: s for s in src["sentences"]}, {x["id"]: x["name"] for x in src["meta"].get("docs", [])}
        brief, L = load_brief(b.path, src)
        r.markdown = (b.path / "brief.md").read_text(encoding="utf-8")
        r.brief_words = brief_words(brief)
        r.statements = _statements(brief, L, by, names)
        r.left_out = [_quote(by[sid], names) for _, sid, _, _ in todo(b.path)]
    if any(i.code not in JUDGED for i in r.errors):
        # An old page and old second-reader tasks would not be those of this brief.
        for old in (page, b.path / "check.task.md", b.path / "check.keys.txt", *(b.path / "verify.d").glob("*.md")):
            old.unlink(missing_ok=True)
        return r
    write_sheets(b.path)
    write_code_check(b.path)
    r.page = render(b.path)
    return r


def check(d: Path, part: str = "") -> list[Issue]:
    issues = run(d, part)
    left = [] if any(i.code == "json" for i in issues) else todo(d, part)
    # Readers of parts run at the same time, so each one has its own file.
    name = f"checks-{re.sub(r'[^A-Za-z0-9_.-]', '-', part)}.md" if part else "checks.md"
    (d / name).write_text("\n".join(["# Checks", *(f"- {i}" for i in issues), "", "# Source sentences that nothing uses, the riskiest first", *(f"- {score:.1f} {sid} [{why or 'plain'}] {text}" for score, sid, why, text in left)]) + "\n", encoding="utf-8")
    return issues


def repair_prompt(result: Result) -> str:
    """The prompt that asks a model to repair the errors of a brief that it wrote."""
    lines = result.markdown.splitlines()

    def said(i: Issue) -> str:
        m = re.fullmatch(r"line (\d+)", i.where)
        n = int(m[1]) if m else 0
        return f"- {i.where}, {i.code}: {i.text}" + (f"\n  > {lines[n - 1]}" if 0 < n <= len(lines) else "")

    return plan.REPAIR.format(prompt=result.bundle.tasks[-1].prompt, brief=result.markdown.strip(), errors="\n".join(said(i) for i in result.errors))


def skim(source: str | Path | Iterable[str | Path], out: str | Path | None = None, *, llm: Callable[[str], str], repairs: int = 1, readers: int = 8, **options) -> Result:
    """Capture, let `llm` read and write, and build. `llm` gets a prompt and returns the reply of a model. Readers of a large source call it from several threads."""
    return finish(capture(source, out, **options), llm=llm, repairs=repairs, readers=readers)


def finish(bundle: Bundle | str | Path, *, llm: Callable[[str], str], repairs: int = 1, readers: int = 8) -> Result:
    """The rest of a skim: the tasks that have no reply yet, the build, and the repairs. Use it again after a model call failed."""
    b = bundle if isinstance(bundle, Bundle) else Bundle(bundle)
    if (first := b.tasks[0]).name == "outline" and not first.done:
        reply = _ask(llm, first.prompt)
        try:
            first.save(reply)
        except SkimError as e:  # one more time, with the reasons
            first.save(_ask(llm, f"{first.prompt}\n\nYour reply was:\n\n{reply}\n\nIt was refused:\n\n{e}\n\nReply with the repaired JSON object, and nothing else."))
    *parts, last = [t for t in b.tasks if t.name != "outline"]
    todo_now = [t for t in parts if not t.done]
    if todo_now:
        with ThreadPoolExecutor(max(1, min(readers, len(todo_now)))) as pool:
            list(pool.map(lambda t: t.save(_ask(llm, t.prompt)), todo_now))
    if not last.done:
        last.save(_ask(llm, last.prompt))
    r = build(b)
    for _ in range(repairs):
        bad = {i.where for i in r.errors}
        if not bad:
            break
        last.save(_ask(llm, repair_prompt(r)))
        new = build(b)
        # A reply with only the repaired lines would remove the rest of the brief, and what is left would have no errors.
        if len(new.statements) < len(r.statements) - len(bad):
            last.save(r.markdown)
            return build(b)
        r = new
    return r


def _ask(llm: Callable[[str], str], prompt: str) -> str:
    reply = llm(prompt)
    if inspect.iscoroutine(reply):
        reply.close()
    if not isinstance(reply, str):
        raise TypeError(f"llm must return the reply as a str, not {type(reply).__name__}. For an async client, pass a function that waits for the reply.")
    return reply
