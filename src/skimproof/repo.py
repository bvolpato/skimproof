"""What is in a repository: what to read, what only to mention, and what to leave out. No code of the repository runs."""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import tomllib
from collections import Counter
from dataclasses import dataclass, field, replace
from fnmatch import fnmatch
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from .bundle import SkimError

LANG = {
    ".rs": "Rust", ".py": "Python", ".pyi": "Python", ".ts": "TypeScript", ".mts": "TypeScript", ".cts": "TypeScript", ".tsx": "TSX", ".js": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript", ".jsx": "JavaScript",
    ".go": "Go", ".java": "Java", ".kt": "Kotlin", ".kts": "Kotlin", ".scala": "Scala", ".c": "C", ".h": "C", ".cc": "C++", ".cpp": "C++", ".cxx": "C++", ".hpp": "C++", ".hh": "C++", ".cs": "C#", ".rb": "Ruby", ".php": "PHP",
    ".swift": "Swift", ".m": "Objective-C", ".mm": "Objective-C", ".sh": "Shell", ".bash": "Shell", ".zsh": "Shell", ".fish": "Shell", ".ps1": "PowerShell", ".sql": "SQL", ".lua": "Lua", ".zig": "Zig", ".ex": "Elixir", ".exs": "Elixir",
    ".erl": "Erlang", ".hs": "Haskell", ".ml": "OCaml", ".clj": "Clojure", ".dart": "Dart", ".r": "R", ".jl": "Julia", ".pl": "Perl", ".vue": "Vue", ".svelte": "Svelte", ".proto": "Protobuf", ".graphql": "GraphQL", ".tla": "TLA+", ".lean": "Lean",
    ".groovy": "Groovy", ".cu": "CUDA", ".cuh": "CUDA", ".bzl": "Starlark", ".star": "Starlark", ".nix": "Nix", ".tf": "Terraform",
    ".s": "Assembly", ".asm": "Assembly", ".qnt": "Quint", ".ad": "ADL",
}
DOC = {".md", ".mdx", ".markdown", ".rst", ".adoc"}
CONFIG = {".toml", ".yaml", ".yml", ".json", ".ini", ".cfg", ".conf", ".gradle", ".properties", ".xml", ".env", ".hcl", ".html", ".htm", ".css", ".scss", ".tmpl", ".j2", ".jinja", ".txtar", ".tbl", ".mk", ".gmk", ".cmake", ".m4", ".bazel", ".bazelrc"}
CONFIG_NAME = ("Dockerfile", "Kconfig", "Kbuild", "Makefile", "MAINTAINERS")
MANIFEST = {"Cargo.toml", "package.json", "pyproject.toml", "setup.py", "setup.cfg", "go.mod", "pom.xml", "build.gradle", "build.gradle.kts", "Gemfile", "composer.json", "Package.swift", "mix.exs", "CMakeLists.txt", "Makefile", "justfile", "Taskfile.yml", "Dockerfile", "docker-compose.yml", "compose.yaml", "compose.yml", "Procfile", "WORKSPACE", "MODULE.bazel", "pnpm-workspace.yaml", "bunfig.toml", "deno.json", "tsconfig.json", "build.sbt", "build.zig", "meson.build", "Rakefile", "CODEOWNERS", "BUILD", "BUILD.bazel"}
PROJECT = {"Cargo.toml", "package.json", "pyproject.toml", "setup.py", "go.mod", "pom.xml", "build.gradle", "build.gradle.kts", "Gemfile", "composer.json", "Package.swift", "mix.exs", "CMakeLists.txt", "build.sbt", "build.zig", "meson.build"}
LOCK = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "Cargo.lock", "uv.lock", "poetry.lock", "go.sum", "Gemfile.lock", "composer.lock", "bun.lock", "bun.lockb", "flake.lock"}
INSTALLED = {"node_modules", "bower_components", "site-packages", "Pods", "Carthage"}  # a package manager puts code there
VENDOR = {"vendor", "vendored", "_vendor", "third_party", "third-party", "thirdparty", "3rdparty"} | INSTALLED
MAYBE_VENDOR = {"external", "extern", "externals", "deps"}  # these can also be first-party code, so they need a license
OUTPUT = {"dist", "__generated__", ".next", "storybook-static"}
NOT_A_DOC = re.compile(r"^(?:licen[cs]e|copying|notice|contributors|code[_-]of[_-]conduct|changelog|changes|history(?=\.|$)|news|releases?|authors|maintainers|security|support|governance|codeowners|pull_request_template|issue_template)\b", re.IGNORECASE)
DESIGN_DOC = re.compile(r"^(?!(?:.*[-_ /.])?(?:style|porting|coding|migrat|upgrad|releas|troubleshoot|faq)).*(?:architect|design|overview|internals|how[-_]?it[-_]?works|guide|concepts|getting[-_]?started|structure|data[-_]?flow|pipeline|development|contract|protocol|glossary)", re.IGNORECASE)
WHOLE_DOC = re.compile(r"^(?:\d+[-_])?(?:architecture(?:[-_]?(?:overview|map))?|overview|how[-_]?it[-_]?works|internals|system[-_]?(?:overview|design)|design)$", re.IGNORECASE)  # about the whole project
TEST = re.compile(r"(?:^|/)(?:tests?|__tests__|e2e|testdata|__snapshots__|__mocks__|selftests?|kunit|test[-_]?utils?|test[-_]support|unittests?)/|^[^/]+/(?:[^/]+/)*testing/(?:[^/]+/)*[^/]+\.(?:go|cc|cpp|h)$|^(?:[^/]+/)?(?:specs?|benches|benchmarks?|fixtures)/|(?:^|/)(?:test_[^/]*|conftest)\.py$|[._-](?:tests?|bench)\.[a-z]+$|\.spec\.[a-z]+$|_spec\.rb$|(?:^|/)tests?\.rs$|_(?:unittest|kunit)\.[a-z]+$", re.IGNORECASE)
# AppTests/Run.swift, App.Tests/Run.cs, androidTest/, RunTest.java, test_run.c
TEST_CASE = re.compile(r"(?:^|/)(?:[\w.]*[a-z0-9.]Tests|\w+Test)/|(?:^|/)\w*[a-z0-9]Tests?\.(?:java|kt|kts|scala|cs|swift|cc|cpp|cxx|php|mm?|groovy)$|(?:^|/)test_[^/]*\.(?:c|cc|cpp|cxx|rb|sh|zig)$")
EXAMPLE = re.compile(r"^(?:[^/]+/)?(?:examples?|demos?|samples?|playground)/", re.IGNORECASE)
GENERATED_NAME = re.compile(r"(?:_pb2(?:_grpc)?\.pyi?|\.pb\.go|\.g\.dart|\.(?:generated|gen)\.[a-z]+|_generated\.[a-z]+|\.min\.(?:js|css)|\.bundle\.js|-bundle\.js)$", re.IGNORECASE)
GENERATED_LINE = re.compile(rb"^[ \t]{0,4}(?://|#|/\*|\*|--|;|<!--)[ \t!*/]{0,6}(?:code generated\b.{0,120}\bdo not (?:edit|modify)|generated by (?:the )?[\w. -]{2,60}[. ]+do not edit|(?:this (?:code|file) (?:is|was|has been) )?(?:auto[- ]?|automatically )generated\b.{0,80}(?:do not (?:edit|modify)|don't edit)|<auto-generated|amalgamated source file)", re.IGNORECASE | re.MULTILINE)
CONSTANT = re.compile(rb"^[ \t{(-]*+(?:#[ \t]*+define[ \t]++\w++[ \t]++[(]?[-0-9]|0x[0-9a-fA-F]|[0-9.]++[ \t]*+,)", re.MULTILINE)
GENERATED_HEAD = re.compile(rb"^\s{0,4}(?://|#|/\*|\*|--|;|<!--|\"\"\")\W{0,8}(?:.{0,80}@generated\b|.{0,60}code generated .{0,60}do not edit|.{0,80}do not edit.{0,60}generated|.{0,40}(?:this file (?:is|was|has been) )?auto(?:matically)?[- ]?generated (?:by|from|file|with|using)|.{0,20}this file (?:is|was) generated)", re.IGNORECASE)
SHEBANG = re.compile(rb"#!\s*\S*(?:/env\s+(?:-S\s+)?(?:\w+=\S+\s+){0,4}|/)(uv(?=\s+run\b)|python|bash|zsh|sh|node|bun|deno|ruby|php|perl)(?:[\d.]*)(?=\s|$)")  # a program without an extension
INTERPRETER = {"uv": "Python", "python": "Python", "bash": "Shell", "zsh": "Shell", "sh": "Shell", "node": "JavaScript", "bun": "TypeScript", "deno": "TypeScript", "ruby": "Ruby", "php": "PHP", "perl": "Perl"}
MADE, MADE_FROM = {"js", "javascript", "dist", "build", "out", "lib", "esm", "cjs", "compiled"}, {"ts", "typescript", "src", "source"}
WRAPPER = {"gradlew", "mvnw", "configure", "config.guess", "config.sub", "install-sh", "depcomp", "missing", "compile", "ltmain.sh", "mkinstalldirs", "test-driver", "ylwrap", "libtool", "sbtx", "bazelisk"}  # programs that a build tool writes
LICENSE = re.compile(r"^(?:licen[cs]e|copying|unlicense)", re.IGNORECASE)
BIG = 1_500_000  # bytes. A larger source file is data or output.
SUBMODULE = "a submodule, which is another repository"
NOTEBOOK = 8_000_000  # bytes. The outputs of a notebook hold images, and they are left out.
NOTEBOOKS = 2  # notebooks to read that the README does not name
DOC_WORDS = 25_000  # words of documents that the agent reads in full


@dataclass
class File:
    path: str
    kind: str  # source, test, example, doc, config, generated, vendored, other
    lang: str = ""
    lines: int = 0
    size: int = 0
    why: str = ""
    data: bytes = b""
    cut: int = 0  # words of the whole document, if only its sections from their start are here

    @property
    def text(self) -> str:
        return self.data.decode("utf-8", "replace")


@dataclass
class Vendored:
    root: str
    name: str
    version: str = ""
    license: str = ""
    files: int = 0
    lines: int = 0
    langs: Counter = field(default_factory=Counter)
    used: int = 0  # files that import it
    said: bool = False  # only .gitattributes says so, and the folder does not
    uses: list[str] = field(default_factory=list)  # path:line of some imports, and of manifests that point to it


@dataclass
class Repo:
    name: str
    root: Path
    commit: str
    remote: str
    base: str  # a link to a file at this commit starts with this
    tree: str  # the folder in the repository, or ""
    dirty: int
    files: list[File]
    vendored: list[Vendored]
    churn: Counter
    blobs: dict[str, str]  # path: object, for all files of a git repository

    def of(self, *kinds: str) -> list[File]:
        return [f for f in self.files if f.kind in kinds]

    def link(self, path: str, a: int = 0, b: int = 0) -> str:
        if not self.base:
            return ""
        from urllib.parse import quote

        return self.base + quote(self.tree + path) + (f"#L{a}" + (f"-L{b}" if b > a else "") if a else "")


def safe(p: str) -> bool:
    """A path that stays in its folder. A tree can hold others."""
    q = PurePosixPath(p)
    return not q.is_absolute() and ".." not in q.parts and "\\" not in p and "\0" not in p


# ---------------------------------------------------------------- git


def git(d: Path, *args: str, data: bytes | None = None, check: bool = True) -> bytes:
    """Read objects and lists from git, and nothing that can run a command that a repository brings: no hooks, monitors, filters, signatures, or fetches of missing objects."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")} | {"GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "none"}
    cmd = ["git", "-C", str(d), "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", "-c", "core.quotepath=off", "-c", "log.showSignature=false", "-c", "safe.bareRepository=explicit", *args]
    try:
        r = subprocess.run(cmd, input=data, capture_output=True, env=env)
    except FileNotFoundError:
        raise SkimError("git is not installed, and a repository needs it.") from None
    if r.returncode and check:
        raise SkimError(f"git {args[0]}: {r.stderr.decode('utf-8', 'replace').strip()[:300]}")
    return r.stdout if not r.returncode else b""


_HOST = re.compile(r"https://(github\.com|gitlab\.com|codeberg\.org|bitbucket\.org)/([\w.-]+)/([\w.-]+?)(?:\.git)?(?:/(?:-/)?tree/([^/?#-][^/?#]*)(?:/([^?#]*))?)?/?(?:[?#].*)?$")


def is_repo_url(target: str) -> bool:
    m = _HOST.fullmatch(target)
    return bool(m) and not (m[1] == "github.com" and m[2].lower() in _SITE)


# Pages of the site, and not owners of repositories.
_SITE = set("about account apps blog codespaces collections contact copilot customer-stories dashboard docs edu education enterprise events explore features gist github-copilot issues join login logout marketplace mobile new nonprofit notifications orgs organizations partners premium-support pricing pulls readme resources search security sessions settings site solutions sponsors stars team topics trending trust-center users watching why-github".split())


def clone(url: str, to: Path) -> tuple[Path, str]:
    """The history and the objects, without a checkout. Returns the clone and the folder that the link names."""
    m = _HOST.fullmatch(url)
    assert m, url
    src = f"https://{m[1]}/{m[2]}/{m[3]}"
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")} | {"GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1", "GIT_ALLOW_PROTOCOL": "https"}
    cmd = ["git", "-c", "core.hooksPath=/dev/null", "clone", "--quiet", "--no-checkout", "--depth", "1", "--single-branch", "--no-tags", *(["--branch", m[4]] if m[4] else []), "--", src, str(to)]
    try:
        r = subprocess.run(cmd, capture_output=True, env=env, timeout=900)
        if not r.returncode:
            # The history without the files says how often each file changes, and it is small. A host that does not filter gives no history.
            for depth, wait in ((400, 120), (40, 120)):  # a project with many merges has a large history at any depth
                more = ["git", "-C", str(to), "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "fetch", "--quiet", "--filter=blob:none", "--depth", str(depth), "--no-tags", "--", "origin"]
                try:
                    subprocess.run([*more, *([f"refs/heads/{m[4]}"] if m[4] else [])], capture_output=True, env=env, timeout=wait)
                    break
                except subprocess.TimeoutExpired:
                    for half in to.glob(".git/objects/pack/tmp_pack_*"):
                        half.unlink(missing_ok=True)
                    (to / ".git/shallow.lock").unlink(missing_ok=True)
    except FileNotFoundError:
        raise SkimError("git is not installed, and a repository needs it.") from None
    except subprocess.TimeoutExpired:
        raise SkimError(f"{src}: git clone took more than 15 minutes. Clone it yourself, and give the folder.") from None
    if r.returncode:
        raise SkimError(f"{src}: {r.stderr.decode('utf-8', 'replace').strip().splitlines()[-1][:300] if r.stderr else 'git clone failed'}")
    return to, (m[5] or "").strip("/")


def public_remote(url: str) -> str:
    """The host and the path of a remote, without a user, a password, or a token. A folder of this machine is private."""
    from urllib.parse import urlsplit

    if m := re.fullmatch(r"(?:[\w.-]+@)?([\w-]+(?:\.[\w-]+)+):(?!//)([\w./~-]+)", url):  # git@github.com:owner/name.git
        host, path = m[1], m[2]
    else:
        u = urlsplit(url)
        if u.scheme not in ("https", "http", "ssh", "git") or not u.hostname:
            return ""
        host, path = u.hostname, u.path
    path = re.sub(r"\.git$", "", path.strip("/"))
    return f"{host}/{path}" if re.fullmatch(r"[\w./~-]+", path) else ""


def _web_base(remote: str, commit: str) -> str:
    host, _, path = remote.partition("/")
    if not path or not commit:
        return ""
    if host == "github.com" or host.startswith("github."):
        return f"https://{host}/{path}/blob/{commit}/"
    if host == "gitlab.com" or host.startswith("gitlab."):
        return f"https://{host}/{path}/-/blob/{commit}/"
    if host == "codeberg.org":
        return f"https://{host}/{path}/src/commit/{commit}/"
    return ""


_COPIES = re.compile(r"repos|vendor|third|deps|extern|upstream|reference|submodule", re.IGNORECASE)
OWN_HIDDEN = {".github", ".gitlab", ".circleci", ".agents", ".claude", ".codex", ".cursor", ".vscode", ".devcontainer", ".storybook", ".config"}


def has_code(d: Path) -> bool:
    """A folder to read as code: a project, or mostly source files. A folder of documents with a few scripts is not."""
    if not d.is_dir():
        return False
    top = {x.name for x in d.iterdir()}
    if top == {".git"}:  # a clone without a checkout
        return sum(os.path.splitext(x)[1].lower() in LANG for x in git(d, "ls-tree", "-r", "--name-only", "HEAD", check=False).decode("utf-8", "replace").splitlines()) >= 5
    project = bool(top & PROJECT) or any((x / m).exists() for x in d.iterdir() if x.is_dir() and not x.name.startswith(".") for m in PROJECT)
    code = docs = n = 0
    for _, dirs, names in os.walk(d):
        dirs[:] = [x for x in dirs if not x.startswith(".") and x not in VENDOR | OUTPUT]
        for name in names:
            e = os.path.splitext(name)[1].lower()
            code += e in LANG and LANG[e] not in ("Shell", "PowerShell", "SQL")
            docs += e in DOC or e in (".html", ".htm", ".pdf", ".txt")
            n += 1
        if n > 20_000:
            break
    # A website of documents has a manifest and some scripts too.
    return code >= 5 and (code * 3 >= docs if project else code > docs)


# ---------------------------------------------------------------- inventory


def _attributes(text: str) -> list[tuple[str, str, bool]]:
    out = []
    for line in text.splitlines():
        parts = line.split()
        for x in parts[1:]:
            m = re.fullmatch(r"(-?)(linguist-(?:vendored|generated))(?:=(true|false))?", x)
            if m and not line.startswith("#"):
                out.append((parts[0], m[2], not m[1] and m[3] != "false"))
    return out


def _matches(pattern: str, path: str) -> bool:
    p = pattern.lstrip("/")
    if p.endswith("/**") or p.endswith("/*") or p.endswith("/"):
        return path.startswith(p.rstrip("*").rstrip("/") + "/")
    return fnmatch(path, p) if "/" in p else fnmatch(PurePosixPath(path).name, p)


def _named(pattern: str, p: str, tree: str) -> str:
    """What a pattern of .gitattributes sets apart: a folder, one file, or the files of a folder with a pattern. Never the whole folder of one file."""
    full = pattern.strip("/*") if pattern.rstrip("*").endswith("/") else ""
    if full and not re.search(r"[*?\[]", full) and (tree + p).startswith(full + "/"):
        return full[len(tree) :] if full.startswith(tree) else full
    q, last = PurePosixPath(p), pattern.rsplit("/", 1)[-1]
    if not re.search(r"[*?\[]", last):
        return p
    return (f"{q.parent}/" if str(q.parent) != "." else "") + last


def _notebook(data: bytes) -> bytes:
    """The text and the code of a notebook as Markdown, without outputs."""
    try:
        t = json.loads(data.decode("utf-8", "replace"))
        lang = str(t.get("metadata", {}).get("kernelspec", {}).get("language") or "python")
        lang = lang if re.fullmatch(r"[\w+#.-]{1,20}", lang) else ""
        out = []
        for c in t["cells"]:
            s = c.get("source") or ""
            s = "".join(s) if isinstance(s, list) else str(s)
            s = re.sub(r"!\[[^\]\n]{0,200}\]\(data:[^)\s]*\)", "", s).strip()
            if s and c.get("cell_type") == "markdown":
                out.append(s + ("\n```" if len(re.findall(r"^ {0,3}```", s, re.MULTILINE)) % 2 else ""))  # a fence ends with its cell
            elif s and c.get("cell_type") == "code":
                fence = "`" * max(3, 1 + max((len(x) for x in re.findall(r"`{3,}", s)), default=0))
                out.append(f"{fence}{lang}\n{s}\n{fence}")
    except (ValueError, KeyError, AttributeError, TypeError, RecursionError):
        return b""
    return ("\n\n".join(out) + "\n").encode("utf-8", "replace") if out else b""


def _package(parts: tuple[str, ...], i: int) -> str:
    """The folder of one vendored package: vendor/name, vendor/@scope/name, or vendor/github.com/owner/name."""
    rest = parts[i + 1 : -1]
    if not rest:
        return "/".join(parts[: i + 1])  # a note or a list next to the packages
    n = 2 if rest[0].startswith("@") else 3 if re.fullmatch(r"[\w-]+\.[a-z.]{2,}", rest[0]) and len(rest) >= 3 else 1
    return "/".join(parts[: i + 1] + rest[:n])


def _head(data: bytes) -> bytes:
    """The comments at the top. A line further down can be a text that a generator writes."""
    out, inside = [], False
    for line in data[:4_000].split(b"\n")[:70]:
        s = line.strip()
        if not (inside or not s or re.match(rb"//|#|/\*|\*|--|;|<!--|\*/|<\?|[\"']use ", s)):
            break
        inside = (inside or s.startswith((b"/*", b"<!--"))) and not re.search(rb"\*/|-->", s[2:] if s.startswith(b"/*") else s)
        out.append(b"* " + line if inside and not re.match(rb"//|#|/\*|\*|<!--", s) else line)
    return b"\n".join(out)


def _table(data: bytes, lines: int) -> bool:
    """A long file of constants: registers of a device, weights, or tables of characters. It has nothing to follow, and no functions."""
    return lines > 1_200 and len(CONSTANT.findall(data)) * 100 > 80 * (data.count(b"\n") - len(_EMPTY.findall(data))) and len(_BODY.findall(data)) < 4


_BODY = re.compile(rb"\)[ \t]{0,9}(?:const[ \t]{0,9})?\{|^[ \t]{0,40}(?:pub |async |export |static )*(?:def|class|func|fn|function)[ \t]", re.MULTILINE)


_EMPTY = re.compile(rb"^[ \t]*(?:/?\*.*|//.*)?$", re.MULTILINE)


def _minified(data: bytes) -> bool:
    n = data.count(b"\n") + 1
    return len(data) > 20_000 and len(data) / n > 250


def inventory(d: Path, folder: str = "", keep_vendored: bool = False) -> Repo:
    """Every file with what it is. In a git repository these are the committed files, so that each line has a lasting link."""
    d = d.expanduser().resolve()
    inside = git(d, "rev-parse", "--is-inside-work-tree", "--is-bare-repository", check=False) if d.is_dir() else b""
    commit = git(d, "rev-parse", "HEAD", check=False).decode().strip() if inside else ""
    entries: list[tuple[str, str, int, str]] = []  # mode, blob, size, path
    dirty, remote, tree, top = 0, "", "", d
    if commit:
        tree = git(d, "rev-parse", "--show-prefix", check=False).decode().strip() or (folder + "/" if folder else "")
        top = Path(git(d, "rev-parse", "--show-toplevel", check=False).decode().strip() or d)
        spec = [f"HEAD:{tree.rstrip('/')}"] if tree else ["HEAD"]
        for row in git(d, "ls-tree", "-r", "-l", "-z", "--full-tree", *spec, check=False).split(b"\0"):
            if row:
                head, _, path = row.partition(b"\t")
                mode, _, blob, size = head.decode().split()
                entries.append((mode, blob, int(size) if size.isdigit() else 0, path.decode("utf-8", "replace")))
        remote = public_remote(git(d, "remote", "get-url", "origin", check=False).decode("utf-8", "replace").strip())
    if not entries:  # no repository, or a folder that is not in the commit
        commit, tree, remote = "", "", ""
        for base, dirs, names in os.walk(d):
            dirs[:] = sorted(x for x in dirs if not x.startswith(".") and x not in ("node_modules", "__pycache__") and not (Path(base) / x / "pyvenv.cfg").exists() and not (Path(base) / x / "source.json").exists() and not (x == "lib" and Path(base).name == "build"))
            for name in sorted(names):
                p = Path(base) / name
                if not name.startswith(".") and p.is_file() and not p.is_symlink():
                    entries.append(("100755" if os.access(p, os.X_OK) else "100644", "", p.stat().st_size, p.relative_to(d).as_posix()))
    if not entries:
        raise SkimError(f"{d} has no {'committed ' if commit else ''}files.")
    paths = {x[3] for x in entries}
    licensed = {str(PurePosixPath(p).parent) for p in paths if LICENSE.match(PurePosixPath(p).name)}
    projects = {str(PurePosixPath(p).parent) for p in paths if PurePosixPath(p).name in PROJECT}

    marked = licensed | projects
    held, held_licensed = ({str(q) for h in hs for q in (PurePosixPath(h), *PurePosixPath(h).parents)} for hs in (marked, licensed))

    def vendor_root(p: str) -> str:
        parts = PurePosixPath(p).parts
        if len(parts) > 2 and parts[0].startswith(".") and parts[0] not in OWN_HIDDEN and _COPIES.search(parts[0]) and "/".join(parts[:2]) in licensed & projects:
            return "/".join(parts[:2])  # a copy of another project, to look at: .repos/name
        for i, x in enumerate(parts[:-1]):
            named = x in VENDOR or x in ("ThirdParty", "Thirdparty", "Third-Party", "Third_Party", "Vendor", "Vendored")
            if named or x in MAYBE_VENDOR:
                home, pack = "/".join(parts[: i + 1]), _package(parts, i)
                known = home in marked or pack in held or f"{home}/modules.txt" in paths
                with_license = home in licensed or pack in held_licensed
                # A folder named "vendor" deep in the source can be about suppliers. Copied code brings a license or a manifest.
                if x in INSTALLED or (named and (known or (i == 0 and x in VENDOR))) or (x in MAYBE_VENDOR and with_license):
                    return pack
        return ""

    attrs: list[tuple[str, str, bool]] = []
    blob_of = {p: b for _, b, _, p in entries}
    want = [(m, b, s, p) for m, b, s, p in entries if m not in ("160000", "120000") and s <= (NOTEBOOK if p.endswith(".ipynb") else BIG) and (_wanted(p) or (m == "100755" and "." not in PurePosixPath(p).name.lstrip(".")))]
    data = _read(d, want, bool(commit))
    if commit and any(x.name != ".git" for x in top.iterdir()):
        dirty = _changed(d, data)
    raw = git(d, "cat-file", "blob", "HEAD:.gitattributes", check=False) if commit else (d / ".gitattributes").read_bytes() if (d / ".gitattributes").is_file() else b""
    attrs = _attributes(raw.decode("utf-8", "replace"))
    files: list[File] = []
    packs: dict[str, Vendored] = {}
    for mode, _, size, p in entries:
        name, ext = PurePosixPath(p).name, PurePosixPath(p).suffix.lower()
        body = data.get(p, b"")
        lang = LANG.get(ext, "") or ("" if ext or not (m := SHEBANG.match(body)) else INTERPRETER[m[1].decode()])
        f = File(p, "other", lang, body.count(b"\n") + bool(body and not body.endswith(b"\n")), size, data=body)
        said = {k: v for pat, k, v in attrs if _matches(pat, tree + p)}
        root = vendor_root(p) if said.get("linguist-vendored") is not False else ""
        if mode == "160000":
            root = p
            packs.setdefault(root, Vendored(root, PurePosixPath(root).name, version=SUBMODULE, said=True))
        attribute = bool(said.get("linguist-vendored")) and not root
        if attribute:
            root = _named(next(pat for pat, k, v in reversed(attrs) if v and k == "linguist-vendored" and _matches(pat, tree + p)), p, tree)
        if mode == "120000" or not safe(p):
            f.kind, f.data = "other", b""
        elif root and not keep_vendored:
            f.kind, f.why = "vendored", root
            v = packs.setdefault(root, Vendored(root, PurePosixPath(root).name, said=attribute))
            if PurePosixPath(root).name in VENDOR and not lang and mode != "160000":
                v.files -= 1
            v.files += 1
            if lang:
                v.langs[lang] += f.lines
                v.lines += f.lines
            if LICENSE.match(name) and not v.license:
                v.license = p
        elif name in LOCK:
            f.kind = "other"
        elif ext == ".ipynb":
            f.data = _notebook(body)
            f.kind, f.lines = ("doc" if f.data else "other"), f.data.count(b"\n")
        elif ext in DOC or name == "README" or (ext == ".txt" and re.match(r"readme|architecture|design", name, re.IGNORECASE)):
            f.kind = "doc"
        elif lang:
            f.kind = "source"
            segs = set(PurePosixPath(p).parts[:-1])
            if said.get("linguist-generated") or name in WRAPPER or (said.get("linguist-generated") is not False and (GENERATED_NAME.search(p) or segs & OUTPUT or size > BIG or _minified(body) or any(GENERATED_HEAD.match(x) for x in body[:1500].splitlines()[:6]) or GENERATED_LINE.search(_head(body)) or _table(body, f.lines))):
                f.kind, f.why = "generated", "generated"
            elif TEST.search(p) or TEST_CASE.search(p):
                f.kind = "test"
            elif EXAMPLE.search(p):
                f.kind = "example"
        elif name in MANIFEST or name.startswith(CONFIG_NAME) or ext in CONFIG:
            f.kind = "config"
        files.append(f)
    _compiled(files)
    for f in files:
        # A vendored or a generated file is only counted.
        if f.kind in ("vendored", "generated", "other") and PurePosixPath(f.path).name not in MANIFEST:
            f.data = b""
    packs = {k: v for k, v in packs.items() if v.files or v.lines}
    for v in packs.values():
        _describe(v, files)
    churn: Counter = Counter()
    if commit:
        rel = [f"--relative={tree}"] if tree else []
        for x in git(d, "log", "-n", "400", "--no-merges", "--no-renames", "--name-only", "--pretty=format:", *rel, check=False).decode("utf-8", "replace").splitlines():
            churn[x] += 1
    pushed = True
    if commit and (refs := git(d, "for-each-ref", "refs/remotes", "--format=%(refname)", check=False).strip()):
        pushed = bool(git(d, "for-each-ref", "refs/remotes", "--contains", commit, "--format=%(refname)", check=False).strip()) if refs else True
    name = PurePosixPath(remote).name if remote else top.name
    if tree:
        name += "/" + tree.rstrip("/")
    r = Repo(name or d.name, d, commit, remote, _web_base(remote, commit) if pushed else "", tree, dirty, files, sorted(packs.values(), key=lambda v: -v.lines), churn, blob_of)
    _usage(r)
    return r


def _compiled(files: list[File]) -> None:
    """JavaScript that a build writes from TypeScript next to it, or in a folder next to it: static/ts/page.ts and static/js/page.js."""
    made: dict[str, list[File]] = {}
    source: dict[str, set[str]] = {}
    for f in files:
        if f.kind == "source" and f.lang in ("TypeScript", "TSX", "JavaScript") and not f.path.endswith(".d.ts"):
            q = PurePosixPath(f.path)
            if f.lang == "JavaScript":
                made.setdefault(str(q.parent), []).append(f)
            else:
                source.setdefault(str(q.parent), set()).add(q.stem)
    for home, rows in made.items():
        for other in source:
            a, b = PurePosixPath(home).parts, PurePosixPath(other).parts
            if a != b:  # js next to ts, or lib next to src
                differ = [(x, y) for x, y in zip(a, b, strict=False) if x != y]
                if len(a) != len(b) or len(differ) != 1 or differ[0][0] not in MADE or differ[0][1] not in MADE_FROM:
                    continue
            same = [f for f in rows if PurePosixPath(f.path).stem in source[other]]
            if len(same) >= 4 and len(same) * 10 >= len(rows) * 8:
                for f in same:
                    f.kind, f.why = "generated", f"compiled from {other}"
                break


def _changed(d: Path, data: dict[str, bytes]) -> int:
    """Files that are not as committed. This compares the bytes, because git would run the filters of the repository to do it."""
    n = 0
    for p, body in data.items():
        q = d / p
        try:
            n += not q.is_symlink() and (not q.is_file() or q.read_bytes().replace(b"\r\n", b"\n") != body.replace(b"\r\n", b"\n"))
        except OSError:
            n += 1
    new = git(d, "ls-files", "--others", "--exclude-standard", "-z", "--", ".", check=False).split(b"\0")
    return n + len([x for x in new if x])


def _wanted(p: str) -> bool:
    n, e = PurePosixPath(p).name, PurePosixPath(p).suffix.lower()
    return e in LANG or e in DOC or e in CONFIG or e in (".txt", ".ipynb") or n in MANIFEST or n.startswith(("README", *CONFIG_NAME))


def _read(d: Path, want: list[tuple[str, str, int, str]], from_git: bool) -> dict[str, bytes]:
    if not from_git:
        return {p: (d / p).read_bytes() for _, _, _, p in want}
    out: dict[str, bytes] = {}
    raw = git(d, "cat-file", "--batch", data="\n".join(b for _, b, _, _ in want).encode() + b"\n") if want else b""
    at = 0
    for _, _, _, p in want:
        end = raw.index(b"\n", at)
        head = raw[at:end].split()
        if len(head) < 3:  # the object is not here, for example in a partial clone
            at = end + 1
            continue
        n = int(head[2])
        out[p] = raw[end + 1 : end + 1 + n]
        at = end + 2 + n
    return out


# ---------------------------------------------------------------- vendored code


def _describe(v: Vendored, files: list[File]) -> None:
    mine = {f.path[len(v.root) + 1 :]: f for f in files if f.kind == "vendored" and f.why == v.root}
    for name, pat_name, pat_ver in (("Cargo.toml", r'^name\s*=\s*"([^"]+)"', r'^version\s*=\s*"([^"]+)"'), ("package.json", r'"name"\s*:\s*"([^"]+)"', r'"version"\s*:\s*"([^"]+)"'), ("pyproject.toml", r'^name\s*=\s*"([^"]+)"', r'^version\s*=\s*"([^"]+)"'), ("setup.py", r'name\s*=\s*["\']([^"\']+)', r'version\s*=\s*["\']([^"\']+)'), ("go.mod", r"^module\s+(\S+)", r"(?!)"), ("VERSION", r"(?!)", r"^\s*v?(\d[\w.]*)\s*$")):
        f = mine.get(name)
        if f and f.data:
            if m := re.search(pat_name, f.text, re.MULTILINE):
                v.name = m[1]
            if m := re.search(pat_ver, f.text, re.MULTILINE):
                v.version = m[1]
            break


def _usage(r: Repo) -> None:
    """Who uses each vendored package: source files that import it, and manifests that point to its folder."""
    own = [f for k in ("source", "example", "test", "config") for f in r.files if f.kind == k and f.data and (k != "config" or (PurePosixPath(f.path).name in MANIFEST or not f.path.endswith(".json")))]
    top: dict[str, set[str]] = {}
    for f in r.files:
        if f.kind == "vendored" and f.path.endswith("/__init__.py"):
            rest = f.path[len(f.why) + 1 :].split("/")
            if len(rest) == 2 or (len(rest) == 3 and rest[0] in ("src", "lib", "python")):
                top.setdefault(f.why, set()).add(rest[-2])
    whole: dict[str, list[Vendored]] = {}  # a name that an import can have
    path: dict[str, list[Vendored]] = {}  # the end of an import path, as Go writes it
    for v in r.vendored:
        if v.said:
            continue  # a folder of this project: an import of its name can mean another part of it
        base = v.name.split("/")[-1] if not v.name.startswith("@") else v.name
        if "." in v.name.split("/")[0]:  # a Go module: github.com/owner/name/v2
            base = re.sub(r"/v\d+$", "", v.name).split("/")[-1]
        for n in {v.name, v.name.replace("-", "_"), base, base.replace("-", "_")} | top.get(v.root, set()):
            if len(n) > 2:
                whole.setdefault(n, []).append(v)
        for n in {"/".join(v.root.split("/")[1:]), v.root, v.name}:
            path.setdefault(n, []).append(v)
    path.pop("", None)
    for f in own:
        t = f.text
        if f.kind == "config":
            if PurePosixPath(f.path).name in MANIFEST:
                for v in r.vendored:
                    if not v.said and v.root in t and (at := re.search(rf"(?<![\w/-])(?:\./)?{re.escape(v.root)}(?![\w-])", t)):
                        v.uses.insert(0, f"{f.path}:{t[: at.start()].count(chr(10)) + 1}")
            continue
        seen: set[int] = set()
        for m in (_GO_IMPORT if f.lang == "Go" else _IMPORTED).finditer(t) if whole else ():
            word, quoted = (None, m[1]) if f.lang == "Go" else (m[1] or m[2], m[3] or m[4])
            if word:
                found = whole.get(word, [])
            else:
                parts = quoted.split("/")
                heads = ["/".join(parts[:k]) for k in range(1, len(parts) + 1)]
                tails = ["/".join(parts[k:]) for k in range(1, len(parts))]
                script = f.lang != "Go" and m[4] is not None
                found = [v for x in heads[:2] for v in whole.get(x, [])] if script else [v for x in heads for v in path.get(x, [])] + [v for x in tails if "/" in x for v in path.get(x, [])]
            for v in found:
                if id(v) not in seen:
                    seen.add(id(v))
                    v.used += 1
                    if len(v.uses) < 4:
                        v.uses.append(f"{f.path}:{t[: m.end() - len(m[0].lstrip())].count(chr(10)) + 1}")
    for v in r.vendored:
        v.uses = v.uses[:4]


_GO_IMPORT = re.compile(r"^[ \t]*(?:import[ \t]+)?(?:[\w.]+[ \t]+)?\"([^\"\n]+)\"", re.MULTILINE)
# import x, use x, import "x" of a script, and the "x" of an import block in Go
_IMPORTED = re.compile(r"^[ \t]*(?:from|import)[ \t]+(@?[\w-]+)\b|\b(?:use|extern crate)[ \t]+(?:::)?(\w+)\b|^[ \t]*(?:import[ \t]+)?(?:[\w.]+[ \t]+)?(?=\")\"([^\"\n]+)\"|(?:from|require\(|import)[ \t]*['\"]([^'\"\n]+)['\"]", re.MULTILINE)


# ---------------------------------------------------------------- documents


IMAGE = re.compile(r"!\[[^\]]*\]\(\s*<?(?!https?:|data:)([^)\s>]+)|<img[^>]+src=[\"'](?!https?:|data:)([^\"']+)", re.IGNORECASE)


def image_path(doc: str, ref: str) -> str:
    raw = unquote(re.sub(r"[?#].*$", "", ref))
    if ":" in raw or raw.startswith("//"):
        return ""
    return os.path.normpath(raw.lstrip("/") if raw.startswith("/") else os.path.join(os.path.dirname(doc), raw)).replace(os.sep, "/")


def images(r: Repo, docs: list[File]) -> dict[str, bytes]:
    """The images that these documents show, from the same commit."""
    known = {f.path: f for f in r.files}
    out: dict[str, bytes] = {}
    for f in docs:
        for m in IMAGE.finditer(f.text):
            p = image_path(f.path, m[1] or m[2])
            g = known.get(p)
            if g and safe(p) and p not in out and g.size <= 4_000_000 and PurePosixPath(p).suffix.lower() in (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"):
                out[p] = git(r.root, "cat-file", "blob", r.blobs[p], check=False) if r.commit else (r.root / p).read_bytes()
    return {p: b for p, b in out.items() if b and not b.startswith(b"version https://git-lfs")}


def _blocks(text: str) -> list[str]:
    """The paragraphs of Markdown. Code in a fence is one block, also with empty lines in it."""
    out: list[str] = []
    now: list[str] = []
    fence = ""
    for line in text.split("\n"):
        mark = re.match(r"\s{0,3}(```+(?=[^`]*$)|~~~+)", line)
        if mark:
            fence = "" if fence and mark[1].startswith(fence) else fence or mark[1][:3]
        if line.strip() or fence:
            now.append(line)
        elif now:
            out.append("\n".join(now))
            now = []
    return out + (["\n".join(now)] if now else [])


def extract(text: str, limit: int) -> str:
    """The start of each section of a long document: all headings, then the first block of each, then the second, up to a number of words."""
    sections: list[list[str]] = [[]]
    for block in _blocks(text):
        if re.search(r"(?m)^ {0,3}(?:\x60{3,}|~~~)", block):
            sections[-1].append(block)
            continue
        title = re.match(r"^(?:(?:[=~+*^-]){3,}\n)?\S[^\n]*\n([=~+*^-])\1{2,}(?=\n|$)", block)
        if title:
            rest = block[title.end():].strip("\n")
            sections.append([title[0], *([rest] if rest else [])])
            continue
        for part in re.split(r"(?m)^(?=#{1,6} )", block):
            if re.match(r"#{1,6} ", part):
                head, _, rest = part.partition("\n")
                sections.append([head, *([rest] if rest.strip() else [])])
            elif part.strip():
                sections[-1].append(part)
    keep: list[set[int]] = [set() for _ in sections]
    used = 0
    for k in range(60):
        for s, kept in zip(sections, keep, strict=True):
            if k < len(s) and (not k or k - 1 in kept) and used + (cost := len(s[k].split())) <= limit:
                kept.add(k)
                used += cost
    if not keep[0] and not any(1 in kept for kept in keep[1:]) and limit - used > 1:
        # If only headings fit, keep a marked prefix of the first prose block under its heading.
        for s, kept in zip(sections, keep, strict=True):
            k = len(kept)
            if k >= len(s) or (s is not sections[0] and not kept):
                continue
            if re.search(r"(?m)`|~~~|^(?: {4}| *\t| *[>|<])", s[k]):
                continue
            for i, word in enumerate(re.finditer(r"\S+", s[k]), 1):
                if i == limit - used - 1:
                    s[k] = s[k][:word.end()] + " …"
                    kept.add(k)
                    break
            break
    return "\n\n".join(s[i].rstrip() for s, kept in zip(sections, keep, strict=True) for i in sorted(kept)) + "\n"


def _links(f: File | None) -> set[str]:
    """Find local links, reference definitions and paths written out in prose."""
    if not f:
        return set()
    out: set[str] = set()
    for m in re.finditer(r"(?:\]\(|^ {0,3}\[[^\]\n]+\]:)\s*<?([^\s)>#?]+)|(?<![\w./:-])((?:[\w.-]+/)*[\w.-]+\.(?:mdx?|rst|adoc|markdown))\b", f.text, re.MULTILINE):
        p = image_path(f.path, m[1] or m[2])
        if not p:
            continue
        out |= {p, p.rstrip("/") + "/README.md", p.rstrip("/") + "/index.md"}
    return out


USER_DOC = re.compile(r"guide|getting[-_]?started|concepts|glossary|tutorial|faq|quick[-_]?start", re.IGNORECASE)
RULES = re.compile(r"^(?:contributing(?:[-_]steps)?|development(?:[-_]process)?|submitting[-_]patches|developing|developers?|hacking|local[-_]?development|contributor[-_]?(?:guide|onboarding)|onboarding|install|building|testing)(?:[-_]?guide)?$", re.IGNORECASE)
NOTE = re.compile(r"[-_](?:(?:re)?design|plan|spec|proposal|rfc|prd)$|^(?:design|plan|spec|proposal)[-_]", re.IGNORECASE)  # about one feature, often before it was built
_ASIDE = re.compile(r"(?:^|/)(?:legal|licenses?|man|manpages?|logo|branding|release_crates|translations|i18n|l10n|locales?)/", re.IGNORECASE)
WIDE = 3_000  # source files: here most documents are about one small thing
LONG, WHOLE_LONG = 2_600, 8_000  # words of a long document that are read: its sections in turn, from their start


def documents(r: Repo, core: list[str] | None = None, limit: int = DOC_WORDS, terms: set[str] | None = None) -> tuple[list[File], list[tuple[File, str]]]:
    """The documents to read, best first, and the others with the reason. First what the project is and how it works, then the rules for a change, then what explains the central folders.

    `terms` are names that are central in the code. A document that says many of them is about how the project works."""
    docs = [f for f in r.of("doc") if f.data.strip()]
    left: list[tuple[File, str]] = []
    rank: list[tuple[float, File]] = []
    by = {f.path: f for f in docs}
    readme = min((f for f in docs if re.match(r"readme", PurePosixPath(f.path).name, re.IGNORECASE)), key=lambda f: (f.path.count("/"), len(f.path)), default=None)
    linked = _links(readme) if readme and "/" not in readme.path else set()
    ruled = {p for x in ("AGENTS.md", "CLAUDE.md", "CONTRIBUTING.md", ".github/CONTRIBUTING.md") for p in _links(by.get(x))}
    overviews = {f.path for f in docs if re.search(r"(?:^|/)(?:architecture|internals|concepts)/(?:index|readme)\.", f.path, re.IGNORECASE)}
    chapters = {p for x in overviews for p in _links(by[x])}
    referenced = {p for f in docs if WHOLE_DOC.match(PurePosixPath(f.path).stem) for p in _links(f)}
    many = Counter(str(PurePosixPath(f.path).parent) for f in docs)
    notes = sum(bool(NOTE.search(PurePosixPath(f.path).stem)) for f in docs)
    home = Counter(str(q) for f in r.of("source") for q in [PurePosixPath(f.path).parent])
    near: dict[str, int] = {}  # a folder, and the place of its best file in the order of the core
    for i, c in enumerate((core or [])[:60]):
        for q in list(PurePosixPath(c).parents)[:3]:
            near.setdefault(str(q), i)
    large = len(docs) > 60
    wide = len(r.of("source")) >= WIDE
    many_files = len(r.of("source")) > 1_000
    for f in docs:
        p = PurePosixPath(f.path)
        where, up = str(p.parent), p.name.upper()
        words = len(f.data.split())
        agent = up in ("AGENTS.MD", "CLAUDE.MD", "GEMINI.MD")
        pointer = f.path in linked or f.path in ruled or f.path in chapters or f.path in referenced
        rules = agent and len(p.parts) == 1 or bool(RULES.match(p.stem)) and (len(p.parts) <= 2 or pointer)
        # A build guide can be named "changes". A title about requirements distinguishes it from a changelog.
        if pointer and re.search(r"requirements to (?:compile|build)", f.text[:300], re.IGNORECASE):
            rules = True
        overview = f.path in overviews or bool(WHOLE_DOC.match(p.stem)) or p.stem.lower() == "concepts"
        if GENERATED_NAME.search(f.path):
            left.append((f, "generated"))
        elif f is not readme and not (overview or rules or pointer) and (len(p.parts) > 2 and words < 25 or large and words < 60 and not agent):
            left.append((f, "only some words"))
        elif _ASIDE.search(f.path):
            left.append((f, "not about how it works"))
        elif not rules and (NOT_A_DOC.match(p.name) or any(NOT_A_DOC.match(x) for x in p.parts[:-1] if x.lower() not in ("support", "security", "history", "releases", "news")) or re.search(r"(?:^|/)\.(?:github|gitlab)/", f.path)):
            left.append((f, "not about how it works"))
        elif re.search(r"(?:^|/)(?:fixtures|testdata)/", f.path) or (re.search(r"(?:^|/)(?:tests?|examples?|node_modules|templates?|results?|data|prompts?)/", f.path, re.IGNORECASE) and not re.match(r"readme", p.name, re.IGNORECASE)):
            left.append((f, "test, example, or data"))
        elif re.search(r"\d{4}-\d{2}-\d{2}|(?:^|/)(?:blog|posts?|archive|adr|rfcs?|decisions|proposals?|experiments?|research|studies|benchmarks?|reports?|logs?|notes|plans?)/", f.path, re.IGNORECASE):
            rank.append((9 + len(p.parts), f))
        elif p.suffix == ".ipynb":
            rank.append((3.5 if f.path in linked else 8.5, f))
        elif not (rules or overview or pointer) and where != "." and many[where] >= 6 and not re.search(r"(?:^|/)(?:docs?|documentation|wiki|website|content)(?:/|$)", where, re.IGNORECASE) and not re.match(r"readme|agents|claude", p.name, re.IGNORECASE):
            left.append((f, "one of many similar files"))
        else:
            said = len((set(re.findall(r"[A-Za-z_][\w/-]{3,}", f.text)) | {w.rstrip(".") for w in re.findall(r"[A-Za-z_][\w./-]{3,}", f.text)}) & terms) if terms else 0
            side = bool(TEST.search(f.path) or SUPPORT.search(re.sub(r"(?:^|/)(?:docs?|documentation)/", "/", f.path, flags=re.IGNORECASE)) or EXAMPLE.search(f.path))
            intro = bool(re.search(r"^(?:# +)?(?:overview of|introduction to|what is|how .{1,50} works)\b", f.text[:240], re.IGNORECASE | re.MULTILINE))
            if f is readme:
                score = 0.0
            elif overview and (f.path in linked or len(p.parts) <= 2 or f.path in overviews and len(p.parts) <= 3):
                score = 0.5
            elif rules:
                score = 0.7 if agent else 0.9
            elif f.path in chapters or overview and not side and (p.stem.lower().startswith("architect") or where in near or said >= 4):
                score = 1.1
            elif f.path in referenced or overview or intro:
                score = 1.6 if not side else 4
            elif notes >= 5 and NOTE.search(p.stem) and f.path not in linked:
                score = 7
            elif agent:
                score = 1.4 + 0.02 * near[where] if where in near else 6 if p.parts[0].startswith(".") or len(p.parts) > 3 else 4.5
            elif DESIGN_DOC.search(p.name) and (f.path in linked or len(p.parts) <= 3):
                # What it is made of, and then how it is used.
                score = (1 if f.path in linked else 2) + (1.5 if USER_DOC.search(p.stem) else 0)
            elif f.path in ruled and len(p.parts) <= 4:
                score = 2.4
            elif re.match(r"readme", p.name, re.IGNORECASE) and len(p.parts) <= 4 and not side and (home[where] >= 3 or any(home[x] for x in (f"{where}/src", f"{where}/lib"))):
                score = 2.5
            elif f.path in linked:
                score = 3
            elif re.match(r"readme", p.name, re.IGNORECASE) and len(p.parts) <= 4:
                score = 6 if side and large else 4
            elif p.name == "SKILL.md" or p.parts[0].startswith("."):
                score = 8
            else:
                score = 6
            if terms and score >= 1.4 and not (pointer or overview) and (wide and (said < 4 or side and said < 12) or large and many_files and said < 2):
                left.append((f, "says little about what is central"))
                continue
            if score >= 1.4:  # A document that names what is central goes before one that only has a good name.
                score = max(1.4, (3 + 0.3 * (score - 3) if wide else score) - min(2 if wide else 1.4, 0.4 * math.log2(1 + said)) + (0.6 if large and not said and terms and not pointer else 0))
                if wide and (intro or f.path in referenced) and said >= 4 and not side:
                    score -= 0.15
            rank.append((score + 0.1 * len(p.parts) * (0.4 if said > 5 else 1), f))
    rank.sort(key=lambda x: (x[0], len(x[1].data)))
    take, n, books = [], 0, 0
    seen: set[bytes] = set()
    for score, f in rank:
        w = len(f.data.split())
        most = WHOLE_LONG if score < 1 and not RULES.match(PurePosixPath(f.path).stem) else LONG if score < 2.4 else LONG // 2
        most = min(most, max(LONG if score < 1.1 else 0, (limit - n) * 2 // 3))
        short = extract(f.text, most) if w > most * 1.3 and most > 300 else ""
        if f.data in seen:
            left.append((f, "a copy"))
        elif score >= 9:
            left.append((f, "a dated or a detailed record"))
        elif short and not short.strip():
            left.append((f, "no section fits the reading limit"))
        elif n and (n + len((short or f.text).split()) > limit or (w > most * 1.3 and len(short.split()) < 250)):
            left.append((f, "past the reading limit"))
        elif score >= 8.5 and f.path.endswith(".ipynb") and books >= NOTEBOOKS:
            left.append((f, "one of many notebooks"))
        else:
            seen.add(f.data)
            take.append(replace(f, data=short.encode(), cut=w) if short else f)
            n += len(take[-1].data.split())
            books += f.path.endswith(".ipynb")
    for i, f in enumerate(take):  # what is left of the limit goes to the documents that were cut, the best first
        if f.cut and (room := limit - n) > 200 and not re.match(r"build|test", PurePosixPath(f.path).stem, re.IGNORECASE):
            words = len(f.data.split())
            whole = by[f.path]
            longer = whole if f.cut - words <= room else replace(f, data=extract(whole.text, words + room).encode())
            n += len(longer.data.split()) - words
            take[i] = longer
    return take, left


# ---------------------------------------------------------------- where it starts, and what it offers


def _line(text: str, pattern: str, flags: int = re.MULTILINE) -> int:
    m = re.search(pattern, text, flags)
    return text[: m.start()].count("\n") + 1 if m else 1


def _started(command: str) -> str:
    """The file that a command of a script runs: bun --watch run src/server.ts."""
    words = command[:2000].split()
    for i, w in enumerate(words):
        if w in ("bun", "node", "tsx", "ts-node", "deno", "nodemon"):
            for x in words[i + 1 : i + 12]:
                if re.fullmatch(r"[\w./@-]{1,200}\.[cm]?[jt]sx?", x):
                    return x.removeprefix("./")
                if x in ("&&", "||", ";", "|"):
                    break
    return ""


def entries(r: Repo, rank: dict[str, float] | None = None) -> list[dict]:
    """Where execution starts, from manifests and from main functions. What has the name of the project is first, and then what calls the most parts."""
    out: list[dict] = []
    by = {f.path: f for f in r.files}
    own = {f.path: f for f in r.files if f.kind in ("source", "example", "config", "generated") and f.data}

    def add(kind: str, name: str, at: str, target: str = "") -> None:
        name = name if isinstance(name, str) and name else r.name
        if not any(x["at"] == at and x["name"] == name for x in out):
            out.append({"kind": kind, "name": name, "at": at, "target": target})

    for p, f in own.items():
        q = PurePosixPath(p)
        home = "" if str(q.parent) == "." else str(q.parent) + "/"
        try:
            if q.name == "Cargo.toml":
                t = tomllib.loads(f.text)
                crate = t.get("package", {}).get("name", "")
                for b in t.get("bin", []):
                    add("binary", b.get("name", crate), f"{p}:{_line(f.text, r'^\[\[bin\]\]')}", home + b.get("path", "src/main.rs"))
                if f"{home}src/main.rs" in by:
                    add("binary", crate, f"{home}src/main.rs:{_line(by[home + 'src/main.rs'].text, r'^[ \t]*(?:pub )?(?:async )?fn main')}")
                if crate and f"{home}src/lib.rs" in by:
                    add("library", crate, f"{home}src/lib.rs:1")
                for x in own:
                    if x.startswith(f"{home}src/bin/") and x.endswith(".rs"):
                        add("binary", PurePosixPath(x).stem, f"{x}:{_line(own[x].text, r'^[ \t]*(?:pub )?(?:async )?fn main')}")
            elif q.name == "package.json":
                t = json.loads(f.text)
                bins = t.get("bin") or {}
                for n, x in ({t.get("name", ""): bins} if isinstance(bins, str) else bins).items():
                    add("command", n, f"{p}:{_line(f.text, r'\"bin\"')}", os.path.normpath(home + x))
                for k in ("main", "module", "browser"):
                    if isinstance(t.get(k), str):
                        add("package", f"{t.get('name', '')} {k}", f"{p}:{_line(f.text, rf'\"{k}\"')}", os.path.normpath(home + t[k]))
                for n, x in (t.get("scripts") or {}).items():  # bun src/server.ts, node --watch src/server.js, tsx src/cli.ts
                    goal = _started(x) if isinstance(x, str) else ""
                    if goal and os.path.normpath(home + goal) in by:
                        add("run", n, f"{p}:{_line(f.text, rf'\"{re.escape(n)}\"[ \t]*:')}", os.path.normpath(home + goal))
                if t.get("scripts"):
                    add("scripts", ", ".join(list(t["scripts"])[:12]), f"{p}:{_line(f.text, r'\"scripts\"')}")
            elif q.name == "pyproject.toml":
                t = tomllib.loads(f.text)
                project = t.get("project", {}).get("name") or t.get("tool", {}).get("poetry", {}).get("name") or ""
                packs = sorted(x for x in by if project and (m := re.fullmatch(rf"{re.escape(home)}(?:src/|lib/|python/)?([A-Za-z_]\w*)/__init__\.py", x)) and by[x].kind == "source" and m[1] not in ("docs", "scripts", "tools", "benchmarks"))
                same = [x for x in packs if PurePosixPath(x).parent.name == project.replace("-", "_").lower()]
                for x in (same or packs)[:4]:
                    add("library", PurePosixPath(x).parent.name, f"{x}:1")
                for n, x in {**t.get("project", {}).get("scripts", {}), **t.get("tool", {}).get("poetry", {}).get("scripts", {})}.items():
                    add("command", n, f"{p}:{_line(f.text, rf'^[ \t]*[\"\']?{re.escape(n)}[\"\']?\s*=')}", str(x))
            elif q.name.startswith("Dockerfile"):
                for m in re.finditer(r"^(?:CMD|ENTRYPOINT)\s+(.+)$", f.text, re.MULTILINE):
                    add("container", m[1][:90], f"{p}:{f.text[: m.start()].count(chr(10)) + 1}")
            elif q.name in ("docker-compose.yml", "compose.yml", "compose.yaml"):
                add("services", ", ".join(re.findall(r"^  ([\w-]+):\s*$", f.text, re.MULTILINE)[:10]), f"{p}:{_line(f.text, r'^services:')}")
        except (ValueError, AttributeError, TypeError, RecursionError):  # a manifest that cannot be read has no entries
            pass
        if f.kind != "source":
            continue
        if q.suffix == ".go" and re.search(r"^func main\(\)", f.text, re.MULTILINE) and re.search(r"^package main\b", f.text, re.MULTILINE):
            add("binary", q.parent.name or r.name, f"{p}:{_line(f.text, r'^func main')}")
        elif q.suffix == ".java" and re.search(r"public static void main\s*\(", f.text):
            add("main", q.stem, f"{p}:{_line(f.text, r'public static void main')}")
        elif q.name == "__main__.py":
            add("module", "python -m " + ".".join(x for x in q.parent.parts if x not in ("src", "lib")), f"{p}:1")
        elif q.suffix == ".py" and (m := re.search(r"^if __name__ == [\"']__main__[\"']:", f.text, re.MULTILINE)):
            add("script", q.name, f"{p}:{f.text[: m.start()].count(chr(10)) + 1}")
        elif q.suffix in (".ts", ".js", ".mjs", ".tsx", ".mts", ".cjs") and (m := re.match(r"#!\S*(?:/env\s+(?:-S\s+)?|/)(bun|node|deno|tsx)\b", f.text)):
            add("script", f"{q.name} ({m[1]})", f"{p}:1")
        elif q.suffix == ".cs" and re.search(r"static\s+(?:async\s+)?(?:void|int|Task(?:<int>)?)\s+Main\s*\(", f.text):
            add("main", q.stem, f"{p}:{_line(f.text, r'static\s+(?:async\s+)?(?:void|int|Task(?:<int>)?)\s+Main')}")
        elif q.suffix in (".c", ".cc", ".cpp", ".cxx", ".m", ".mm") and re.search(r"^(?:int|auto|void)\s+main\s*\(", f.text, re.MULTILINE):
            add("binary", q.stem if q.stem != "main" else q.parent.name or r.name, f"{p}:{_line(f.text, r'^(?:int|auto|void)\s+main\s*\(')}")
        elif q.suffix == ".kt" and re.search(r"^(?:suspend )?fun main\s*\(", f.text, re.MULTILINE):
            add("main", q.stem, f"{p}:{_line(f.text, r'^(?:suspend )?fun main')}")
        elif q.suffix == ".scala" and (m := re.search(r"^[ \t]{0,40}(?:@main[ \t]+def[ \t]+\w+|def main[ \t]*\(|object[ \t]+\w+[ \t]+extends[ \t]+App\b)", f.text, re.MULTILINE)):
            add("main", q.stem, f"{p}:{f.text[: m.start()].count(chr(10)) + 1 + m[0].count(chr(10))}")
        elif q.suffix == ".swift" and (q.name == "main.swift" or re.search(r"^@main\b", f.text, re.MULTILINE)):
            add("main", q.parent.name if q.name == "main.swift" else q.stem, f"{p}:{_line(f.text, r'^@main')}")
        elif q.suffix == ".zig" and re.search(r"^pub fn main\(", f.text, re.MULTILINE):
            add("binary", q.stem if q.stem != "main" else r.name, f"{p}:{_line(f.text, r'^pub fn main')}")
        elif q.suffix == ".rb" and ("/" not in p or p.startswith(("bin/", "exe/"))):
            add("script", q.name, f"{p}:1")
        elif not q.suffix and f.lang:
            add("script", q.name, f"{p}:1")
        elif q.suffix == ".sh" and ("/" not in p or p.startswith(("bin/", "scripts/"))):
            add("script", q.name, f"{p}:1")
    order = {"binary": 0, "command": 1, "main": 1, "run": 1, "module": 2, "package": 3, "library": 3, "services": 4, "container": 4, "scripts": 5, "script": 6}
    short = r.name.rsplit("/", 1)[-1].lower()
    same_name = Counter(x["name"] for x in out if x["kind"] == "binary")  # asm-offsets in each architecture is a step of the build

    def key(x: dict) -> tuple:
        same = x["name"].rsplit("/", 1)[-1].lower() in (short, "python -m " + short)
        p = x["at"].rsplit(":", 1)[0]
        return (0 if same and (order.get(x["kind"], 9) < 4 or "/" not in p) else 1, order.get(x["kind"], 9) + (3 if same_name[x["name"]] > 4 else 0), bool(SUPPORT.search(x["at"])), -(rank or {}).get(x["target"] if x["target"] in by else p, 0), x["at"].count("/"), x["at"])

    return sorted(out, key=key)


# Code that supports a project and is seldom its core.
SUPPORT = re.compile(r"(?:^|/)\.[\w-]+/|(?:^|/)(?:scripts?|tools?|ci|bench\w*|hack|website|site|docs?|[Dd]ocumentation|migrations)/|(?:^|/)(?:setup|build)\.\w+$|\.config\.\w+$")

SURFACES = (
    ("HTTP route", re.compile(r"@\w+\.(get|post|put|delete|patch|route|websocket)\(\s*[frb]?[\"']([^\"']*)|\b(?:app|router|fastify|server|api|mux|r)\.(get|post|put|delete|patch|all|HandleFunc|Handle)\(\s*[\"'`](/[^\"'`]*)|\.route\(\s*\"(/[^\"]*)\"|\b(?:pathname|(?:url|req|request|self|r)\.(?:path|URL\.Path))\s*===?\s*[\"'`](/[^\"'`]*)|@(Get|Post|Put|Delete|Patch|Request)Mapping\(\s{0,20}(?:(?:value|path)\s{0,9}=\s{0,9})?\{?\s{0,20}\"([^\"]*)\"", re.IGNORECASE)),
    ("command", re.compile(r"\.add_parser\(\s*[\"']([\w:-]+)|@\w+\.command\(\s*(?:name\s*=\s*)?[\"']([\w:-]+)|\.command\(\s*[\"'`]([\w:-]+)")),
    ("environment", re.compile(r"(?:os\.environ(?:\.get)?[\[(]|os\.getenv\(|env::var(?:_os)?\(|os\.Getenv\(|System\.getenv\(|Deno\.env\.get\(|\bgetenv\(|Environment\.GetEnvironmentVariable\(|ENV(?:\.fetch\(|\[))\s*[\"']([A-Z][A-Z0-9_]+)|(?:process|Bun|import\.meta)\.env\.([A-Z][A-Z0-9_]+)")),
    ("table", re.compile(r"CREATE\s+(?:VIRTUAL\s+)?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[\"'`]?(?!IF\b)([A-Za-z_][\w.{}]*)", re.IGNORECASE)),
)


def surfaces(r: Repo) -> dict[str, list[tuple[str, str]]]:
    """Names that a user or another system sees: routes, commands, environment variables, and tables, each with its first place."""
    out: dict[str, dict[str, str]] = {k: {} for k, _ in SURFACES}
    for f in r.of("source"):
        t = f.text
        for kind, pat in SURFACES:
            for m in pat.finditer(t):
                g = [x for x in m.groups() if x]
                verb = kind == "HTTP route" and len(g) > 1 and g[0].upper()
                name = (g[1] if verb in ("HANDLEFUNC", "HANDLE", "ROUTE", "ALL", "REQUEST") else f"{verb} {g[1]}") if verb else (g[-1] if g else "")
                if name and name not in out[kind]:
                    out[kind][name] = f"{f.path}:{t[: m.start()].count(chr(10)) + 1}"
        for m in re.finditer(r"\bBun\.serve\s{0,9}(?:<[^>(]{0,80}>)?\(", t):  # routes: { "/api/runs": { GET: ... } }
            part = t[m.end() : m.end() + 20_000]
            at = part.find("routes")
            if at >= 0 and part[:at].count("}") <= part[:at].count("{") + 1:
                for k in re.finditer(r"[\"'`](/[^\"'`\n]*)[\"'`]\s*:", part[at:]):
                    out["HTTP route"].setdefault(k[1], f"{f.path}:{t[: m.end() + at + k.start()].count(chr(10)) + 1}")
    return {k: list(v.items()) for k, v in out.items() if v}
