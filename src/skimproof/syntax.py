"""Definitions and calls, from syntax trees. A call is proved, or only fits by name, and the two are never mixed.

Proved means: the import, the path, or the type that the code gives for the receiver leads to the file with the definition. A name
that two imports bind, a parameter with the name of a function, a variable with two types, or a type of a library proves nothing.
"""

from __future__ import annotations

import json
import os
import pickle
import re
import subprocess
import sys
import threading
import tomllib
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import partial
from pathlib import PurePosixPath

from . import grammars
from .binders import bound
from .bundle import SkimError
from .hierarchy import Hierarchy
from .repo import File, Repo

PARSED = ("Rust", "Python", "TypeScript", "TSX", "JavaScript", "Go", "Java", *grammars.PARSED)
PROVED, NAME = "proved", "name"
MANY = "?"  # a name that the file binds to two things


@dataclass(eq=False, slots=True)
class Def:
    id: int
    path: str
    name: str
    owner: str
    kind: str  # function, method, class, interface, const, macro
    start: int
    end: int
    test: bool
    sign: str  # the signature, on one line
    doc: str = ""
    space: str = ""  # the namespace or the package, where a language has one
    lo: int = -1  # how many arguments it takes, at least and at most
    hi: int = -1
    loose: bool = False  # what runs can be in another type: virtual, override, abstract
    static: bool = False  # only for its own file
    held: bool = False  # a field of an object literal, so that its name alone does not mean it
    outer: str = ""  # the types around it, as One.Entry
    key: str = ""  # in C++: the types of its parameters, to tell overloads apart
    on_class: bool = False  # in Ruby: a method of the class, and not of its objects

    @property
    def label(self) -> str:
        return f"{self.owner}.{self.name}" if self.owner else self.name


@dataclass(slots=True)
class Call:
    caller: int  # -1 is the body of the file
    path: str
    line: int
    name: str
    qual: str  # what stands before the name: a module, a type, a marker for a known type (@T, self:T, @T|field), "" or "?"
    form: str  # free, path, method, new
    to: int = -1
    how: str = ""
    n: int = -1  # how many arguments it gives
    space: str = ""
    outer: str = ""
    dot: bool = False  # in C++: value.name(), and not value->name()


@dataclass
class Index:
    defs: list[Def] = field(default_factory=list)
    calls: list[Call] = field(default_factory=list)
    imports: dict[str, dict[str, str]] = field(default_factory=dict)  # path: local name: where it comes from
    test_lines: Counter = field(default_factory=Counter)
    failed: list[str] = field(default_factory=list)
    fields: dict[tuple[str, str], set[tuple[str, str]]] = field(default_factory=lambda: defaultdict(set))  # (type, field): (its type, the file that says so)
    declared: dict[str, set[tuple[str, str]]] = field(default_factory=lambda: defaultdict(set))  # in C and C++: (type, function) that a file declares
    protos: dict[tuple[str, str], list[tuple[str, str, int, int, str]]] = field(default_factory=lambda: defaultdict(list))  # (type, function): path, namespace, fewest and most arguments, types
    alias: dict[str, dict[str, str]] = field(default_factory=lambda: defaultdict(dict))  # in C and C++: path: name: the type or the namespace that it stands for
    loose: set[tuple[str, str]] = field(default_factory=set)  # (type, method) that is declared virtual
    hidden: set[tuple[str, str, str]] = field(default_factory=set)  # (path, type, name) that the body of a Python class sets
    bases: dict[tuple[str, str], list[str]] = field(default_factory=lambda: defaultdict(list))  # (path, type): what it extends

    _named: dict[str, list[Def]] = field(default_factory=dict)

    def defs_named(self, name: str) -> list[Def]:
        """The types with a name."""
        if not self._named:
            for d in self.defs:
                if d.kind in ("class", "interface"):
                    self._named.setdefault(d.name, []).append(d)
        return self._named.get(name, [])

    def add_call(self, caller: int, path: str, line: int, name: str, qual: str, form: str) -> Call:
        self.calls.append(Call(caller, path, line, name, qual, form))
        return self.calls[-1]


def _parsers(langs: set[str] | None = None) -> dict:
    langs = set(PARSED) if langs is None else langs
    try:
        more = grammars.parsers(langs)
        import tree_sitter_go
        import tree_sitter_java
        import tree_sitter_javascript
        import tree_sitter_python
        import tree_sitter_rust
        import tree_sitter_typescript
        from tree_sitter import Language, Parser
    except ImportError:
        raise SkimError('To read code, install skimproof with the extra "code": uv add "skimproof[code]", or uvx --from "skimproof[code]" skimproof. To read only the documents of this folder, add --docs.') from None
    raw = {
        "Rust": tree_sitter_rust.language, "Python": tree_sitter_python.language, "JavaScript": tree_sitter_javascript.language, "Go": tree_sitter_go.language,
        "Java": tree_sitter_java.language, "TypeScript": tree_sitter_typescript.language_typescript, "TSX": tree_sitter_typescript.language_tsx,
    }
    return {**{k: Parser(Language(f())) for k, f in raw.items()}, **more}


def index(r: Repo) -> Index:
    x = Index()
    files = [f for f in r.of("source", "example", "test") if f.data]
    langs = {f.lang for f in files}
    if langs & {"C++", "CUDA"}:  # the headers of a C++ project are C++, and in a C project only those next to C++
        plus = sum(f.lines for f in files if f.lang in ("C++", "CUDA"))
        mostly_c = plus * 8 < sum(f.lines for f in files if f.lang == "C" and not f.path.endswith(".h"))
        for f in files:
            if f.lang == "C" and f.path.endswith(".h") and (not mostly_c or _PLUS.search(f.data)):
                f.lang = "C++"
        langs = {f.lang for f in files}
    parsers = _parsers(langs)
    files = [f for f in files if f.lang in parsers]
    if sum(len(f.data) for f in files) > MANY_BYTES and (os.cpu_count() or 1) > 2:
        _parse_apart(x, files)
    else:
        _parse(x, files, parsers)
    for c in x.calls:
        if c.qual.startswith("field:"):
            owner, _, name = c.qual[6:].partition("|")
            said = x.fields.get((owner, name), ())
            stem = os.path.splitext(c.path)[0]
            seen = {v.rsplit("/", 1)[-1].lstrip("<") for k, v in x.imports.get(c.path, {}).items() if k.startswith("#")} if said else set()
            # Another file with a type of this name says nothing, unless it is a header of this one.
            mine = any(p == c.path or os.path.splitext(p)[0] == stem or p.rsplit("/", 1)[-1] in seen for _, p in said)
            c.qual = f"self:{owner}|{name}" if mine else name
    grammars.namespaces(x)
    _Resolver(x, r).run()
    return x


_PLUS = re.compile(rb"^[ \t]{0,40}(?:(?:inline[ \t]{1,9})?namespace\b|template[ \t]{0,9}<|using[ \t]{1,9}(?:namespace\b|\w{1,60}[ \t]{0,9}=|\w{1,60}::)|class[ \t]{1,9}\w[\w \t:]{0,80}[{:]|(?:public|private|protected)[ \t]{0,9}:)|\bstd::", re.MULTILINE)
MANY_BYTES = 8_000_000  # of source: from here on, several processes parse it


def _parse(x: Index, files: list[File], parsers: dict) -> None:
    """In a thread of its own, so that the same nesting is too deep in one process and in several."""
    failed: list[BaseException] = []

    def run() -> None:
        try:
            _parse_here(x, files, parsers)
        except BaseException as e:
            failed.append(e)

    before = threading.stack_size(64 * 1024 * 1024)
    try:
        t = threading.Thread(target=run)
        t.start()
    finally:
        threading.stack_size(before)
    t.join()
    if failed:
        raise failed[0]


def _parse_here(x: Index, files: list[File], parsers: dict) -> None:
    for f in files:
        try:
            if f.lang in grammars.FAMILY:
                grammars.Walk(x, f, parsers[f.lang], partial(_define, x)).run()
            else:
                flow = f.lang == "JavaScript" and bool(_IS_FLOW.search(f.data[:1500]))
                _File(x, f, parsers["TSX" if flow else f.lang], flow).run()
        except RecursionError:
            x.failed.append(f.path)


def _work() -> None:
    """What a process of `_parse_apart` does. It reads its files from standard input, and writes their index."""
    files = pickle.load(sys.stdin.buffer)
    x = Index()
    _parse(x, files, _parsers({f.lang for f in files}))
    pickle.dump(x, sys.stdout.buffer, protocol=5)


def _parse_apart(x: Index, files: list[File]) -> None:
    """Parse in several processes. The result is the same as from one, because the parts are joined in order. A file that ends a process only fails itself."""
    # Not multiprocessing: it would run the script of a caller of the library again.
    cmd = [sys.executable, "-I", "-c", f"import sys; sys.path[:] = {[str(p) for p in sys.path if p]!r}; from skimproof.syntax import _work; _work()"]
    try:
        ready = not subprocess.run(cmd, input=pickle.dumps([]), capture_output=True, timeout=120).returncode
    except (OSError, subprocess.TimeoutExpired):
        ready = False
    if not ready:  # there is no Python to start, for example in a frozen program
        _parse(x, files, _parsers({f.lang for f in files}))
        return
    few = max(2, min(12, (os.cpu_count() or 4) - 2))
    each = max(1_500_000, sum(len(f.data) for f in files) // (few * 4))
    parts: list[list[File]] = [[]]
    size = 0
    for f in files:
        if size + len(f.data) > each and parts[-1]:
            parts.append([])
            size = 0
        parts[-1].append(f)
        size += len(f.data)

    def run(part: list[File]) -> list[Index]:
        try:
            done = subprocess.run(cmd, input=pickle.dumps(part, protocol=5), capture_output=True, timeout=60 + sum(len(f.data) for f in part) // 20_000)
            if not done.returncode:
                return [pickle.loads(done.stdout)]
        except subprocess.TimeoutExpired:
            pass
        if len(part) == 1:
            return [Index(failed=[part[0].path])]
        half = len(part) // 2
        return run(part[:half]) + run(part[half:])

    with ThreadPoolExecutor(few) as pool:
        for found in pool.map(run, parts):
            for y in found:
                _join(x, y)


def _join(x: Index, y: Index) -> None:
    base = len(x.defs)
    for d in y.defs:
        d.id += base
    for c in y.calls:
        if c.caller >= 0:
            c.caller += base
    x.defs += y.defs
    x.calls += y.calls
    x.imports.update(y.imports)
    x.test_lines.update(y.test_lines)
    x.failed += y.failed
    x.loose |= y.loose
    x.hidden |= y.hidden
    for k, v in y.fields.items():
        x.fields[k] |= v
    for k, v in y.declared.items():
        x.declared[k] |= v
    for k, w in y.protos.items():
        x.protos[k] += w
    for k, a in y.alias.items():
        x.alias[k].update(a)
    for k, b in y.bases.items():
        x.bases[k] += b


# JavaScript with the types of Flow, as TypeScript reads them: what only Flow has is taken out, and each line stays a line.
# These are parts of types. A name that a function binds must stay bound, or a call of it looks like a call of an import.
_FLOW = [
    (re.compile(rb"(?<=[:=|<,(&>\[])(\s{0,40})\?(?=\s{0,40}[A-Za-z_$({\[|\"'])"), lambda m: m[1] + b" "),  # ?T
    (re.compile(rb"\{\|(?!\|)"), lambda m: b"{ "),
    (re.compile(rb"(?<!\|)\|\}"), lambda m: b" }"),
    (re.compile(rb"^([ \t]{0,40}(?:export\s{1,9})?)opaque(?=\s{1,9}type\b)", re.MULTILINE), lambda m: m[1]),
    (re.compile(rb"\bimport(\s{1,9})typeof\b"), lambda m: b"import" + m[1] + b"type"),
    (re.compile(rb"(?<=[{,;])(\s{0,200})[+-](?=(?:\w{1,80}|\[[^\]\n]{0,120}\])\??\s{0,9}:)"), lambda m: m[1]),  # +name: T
    (re.compile(rb"([,{;]\s{0,200})\.\.\.(?=\s{0,200}(?:,\s{0,200})?\})"), lambda m: m[1]),
    (re.compile(rb"\binterface(?:\s{1,40}extends\s{1,40}[\w$.]{1,80})?(?=\s{0,40}\{)"), lambda m: b" "),
]
_FLOW_PLAIN = re.compile(rb"any|boolean|number|string|symbol|bigint|undefined|unknown|never|object")
_FLOW_WORD = re.compile(rb"void|null")
_FLOW_TYPES = re.compile(rb"[\w$.\s|&,?]*(?:(?:<[^<>()]{0,120}>|(?<=\w)\[\])[\w$.\s|&,?]*)*")  # A | B, Array<T>, T[]
_FLOW_NAME = re.compile(rb"([A-Za-z_$][\w$.]{0,120})(<[^<>()=;]{1,160}>)?\Z")
_IS_FLOW = re.compile(rb"^[ \t]{0,40}(?:/\*+|//|\*)[^\n]{0,200}@flow(?![\w-])", re.MULTILINE)


def _flow(data: bytes) -> bytes:
    for pat, to in _FLOW:
        data = pat.sub(lambda m, to=to: (new := to(m)) + b"\n" * (m[0].count(b"\n") - new.count(b"\n")), data)
    out: list[bytes] = []
    at = 0
    for m in re.finditer(rb"=>", data):  # a function type can have a parameter with no name: T => T, (A | B) => T, (() => T) => T
        end = len(data[max(0, m.start() - 200) : m.start()].rstrip()) + max(0, m.start() - 200)
        if end <= at:
            continue
        new = None
        if data[end - 1 : end] == b")":
            depth, i = 0, end - 1
            while i >= max(at, end - 600):
                depth += (data[i] == 41) - (data[i] == 40)
                if not depth:
                    break
                i -= 1
            else:
                continue
            start, inside = i, data[i + 1 : end - 1]
            if _FLOW_PLAIN.fullmatch(inside.strip()):
                new = b"(" + inside + b": any)"
            elif _FLOW_WORD.fullmatch(inside.strip()):
                new = b"(_: " + inside + b")"
            elif re.match(rb"\s*\(", inside) and b"=>" in inside or re.search(rb"[|&>]|\w\[\]", inside) and _FLOW_TYPES.fullmatch(inside):
                new = b"(_: " + inside + b")"
        elif name := _FLOW_NAME.search(data, max(at, end - 300), end):
            start = name.start()
            new = b"(_: " + name[0] + b")" if name[2] or b"." in name[1] else b"(" + name[0] + b")"
            if data[max(0, start - 1) : start] in (b")", b"]", b"."):
                new = None
        before = data[max(0, start - 60) : start].rstrip() if new else b""
        if new and not (before.endswith(b":") and before[:-1].rstrip().endswith(b")")):  # (x: A): T => ... is an arrow function with a return type
            out += [data[at:start], new]
            at = end
    return b"".join(out) + data[at:]


def _define(x: Index, n, name: str, owner: str, kind: str, test: bool, path: str, lines: list[str]) -> int:
    a, b = n.start_point[0] + 1, n.end_point[0] + 1
    body = n.child_by_field_name("body")
    end = body.start_point[0] + 1 if body is not None else min(b, a + 8)
    sign = re.sub(r"\s+", " ", " ".join(lines[a - 1 : max(a, end)])).strip()[:260]
    doc: list[str] = []
    i = a - 2
    while i >= 0 and re.match(r"\s*(?:///?!?|\*|/\*\*?|#(?!!|include|define|if|endif|else|pragma)|\[|@\w|template)", lines[i]) and len(doc) < 14:
        doc.insert(0, lines[i])
        i -= 1
    said = [re.sub(r"^\s*(?://[/!]?|/\*\*?|\*/?|#+)\s?|\s*\*/\s*$|</?summary>", "", y).strip() for y in doc if not re.match(r"\s*(?:\[|@|template)", y)]
    x.defs.append(Def(len(x.defs), path, name, owner, kind, a, b, test, sign, next((y for y in said if y and not y.startswith(("@", "\\"))), "")[:160]))
    return len(x.defs) - 1


# ---------------------------------------------------------------- one file

_FUNCTIONS = {
    "Rust": {"function_item", "function_signature_item"}, "Python": {"function_definition"}, "Go": {"function_declaration", "method_declaration"}, "Java": {"method_declaration", "constructor_declaration"},
    "JS": {"function_declaration", "generator_function_declaration", "method_definition"},
}
_TYPES = {
    "Rust": {"struct_item", "enum_item", "trait_item", "union_item"}, "Python": {"class_definition"}, "Go": {"type_spec"}, "Java": {"class_declaration", "interface_declaration", "enum_declaration", "record_declaration"},
    "JS": {"class_declaration", "abstract_class_declaration", "interface_declaration", "type_alias_declaration", "enum_declaration"},
}
_OPEN = {"trait_item", "interface_declaration", "abstract_class_declaration"}  # what is called can be in another type
_LAMBDA = {"lambda", "arrow_function", "function_expression", "generator_function", "closure_expression", "func_literal", "lambda_expression"}
_RUST_TEST = re.compile(r"#\[\s*(?:cfg\s*\(\s*(?:test\b|all\s*\(\s*test\b|any\s*\(\s*test\b)|(?:[\w:]+::)?test\b|bench\b|rstest\b|proptest\b)")
_WRAP = re.compile(r"(?:[\w:.]*\b)?(?:Arc|Rc|Box|Option|Mutex|RwLock|RefCell|Cell|OnceLock|OnceCell|Pin|Cow|Optional|Promise|Awaited|ClassVar|Annotated|Final|Readonly|MutexGuard|RwLockReadGuard|RwLockWriteGuard)\s*[<\[](.*)[>\]]$", re.DOTALL)
_NOTHING = {"None", "null", "undefined", "nil"}
_WRAPPER = re.compile(r"memo|forwardRef|observer|useCallback|useEvent|useEffectEvent|debounce|throttle|once|memoize\w*|cache|fn|fnUntraced|with[A-Z]\w*|define[A-Z]\w*|create\w*(?:Handler|Thunk|Action|Middleware)|\w*Handler")


class _File:
    def __init__(self, x: Index, f: File, parser, flow: bool = False) -> None:
        self.x, self.f, self.parser, self.flow = x, f, parser, flow
        self.lang = "JS" if f.lang in ("TypeScript", "TSX", "JavaScript") else f.lang
        self.imports: dict[str, str] = {}
        # One scope for the file and one for each function: names that code binds there, with the type if the code says it, or "".
        self.scopes: list[dict[str, str]] = [{}]
        self.space, self.chain, self.bound, self.given = "", [], Counter(), set()  # in Java: the package, the types around, and what a method binds
        self.generic: set[str] = set()
        self.bodies: list[int] = []  # the functions around, as nodes

    def run(self) -> None:
        root = self.parser.parse(_flow(self.f.data) if self.flow else self.f.data).root_node
        if self.lang == "Java" and (m := re.search(rb"^[ \t]{0,40}package[ \t]+([\w.]+)[ \t]*;", self.f.data, re.MULTILINE)):
            self.space = m[1].decode()
        self.x.imports[self.f.path] = self.imports
        self.lines = self.f.text.split("\n")
        self._imports(root)
        self._fields(root)
        self._walk(root, "", -1, self.f.kind == "test")

    def text(self, n) -> str:
        return n.text.decode("utf-8", "replace") if n is not None else ""

    def _def(self, n, name: str, owner: str, kind: str, test: bool) -> int:
        a, b = n.start_point[0] + 1, n.end_point[0] + 1
        body = n.child_by_field_name("body")
        end = body.start_point[0] + 1 if body is not None else min(b, a + 8)
        sign = re.sub(r"\s+", " ", " ".join(self.lines[a - 1 : max(a, end)])).strip()[:260]
        d = Def(len(self.x.defs), self.f.path, name, owner, kind, a, b, test, sign, self._doc(n, a))
        if self.lang == "Java" and (ps := n.child_by_field_name("parameters")) is not None and ps.type == "formal_parameters":
            kinds = [p.type for p in ps.named_children if p.type in ("formal_parameter", "spread_parameter")]
            many = "spread_parameter" in kinds
            d.lo, d.hi = len(kinds) - many, 99 if many else len(kinds)
        d.space, d.outer = self.space, ".".join(self.chain)
        self.x.defs.append(d)
        return d.id

    def _doc(self, n, a: int) -> str:
        if self.lang == "Python":
            body = n.child_by_field_name("body")
            first = body.named_children[0] if body is not None and body.named_children else None
            s = first if first is not None and first.type == "string" else first.named_children[0] if first is not None and first.type == "expression_statement" and first.named_children and first.named_children[0].type == "string" else None
            return re.sub(r"^[rRbBuU]*[\"']{1,3}\s*|\s*[\"']{1,3}$", "", self.text(s)).strip().split("\n")[0][:160] if s is not None else ""
        out: list[str] = []
        i = a - 2
        while i >= 0 and re.match(r"\s*(?:///?!?|\*|/\*\*?|#\[|@\w)", self.lines[i]) and len(out) < 12:
            out.insert(0, self.lines[i])
            i -= 1
        said = [re.sub(r"^\s*(?://[/!]?|/\*\*?|\*/?)\s?|\s*\*/\s*$", "", x).strip() for x in out if not re.match(r"\s*(?:#\[|@)", x)]
        return next((x for x in said if x and not x.startswith("@")), "")[:160]

    # ------------------------------------------------ types, where the code says them

    def _bare(self, t: str) -> str:
        """A type with its path, and without references, wrappers, and arguments: &mut Arc<Mutex<db::Store>> is db::Store. Two types are none."""
        generic = self.generic
        t = re.sub(r"'\w+\s*,?\s*|\b(?:mut|dyn|impl|const|readonly|final)\s+", "", t.strip().lstrip(":").strip()).strip().strip("&*? ").strip("'\"")
        for _ in range(4):
            m = _WRAP.match(t)
            if not m:
                break
            t = m[1].strip().lstrip("&*?").strip()
        parts = [x for x in re.split(r"\s*\|\s*", t) if x.strip() and x.strip() not in _NOTHING]
        if len(parts) != 1 or parts[0].startswith(("(", "{", "[")):
            return ""
        t = re.split(r"[<\[({,\s]", parts[0].strip())[0].lstrip("&*")
        return t if t not in generic and re.fullmatch(r"[\w$]+(?:(?:::|\.)[\w$]+)*", t) else ""

    def _made(self, n) -> str:
        """The type that an expression makes: Store(...), new Store(...), Store::new(...), Store { ... }, &Store{...}. "Store!open" is what Store::open returns."""
        if n is None:
            return ""
        if n.type in ("await_expression", "try_expression", "reference_expression", "unary_expression", "await", "parenthesized_expression") and n.named_children:
            return self._made(n.named_children[0])
        if n.type in ("struct_expression", "composite_literal", "object_creation_expression"):
            return self._bare(self.text(n.child_by_field_name("name") or n.child_by_field_name("type")))
        if n.type == "new_expression":
            return self._bare(self.text(n.child_by_field_name("constructor")))
        if n.type in ("call", "call_expression"):
            fn = n.child_by_field_name("function")
            s = self.text(fn)
            if self.lang == "Rust" and (m := re.fullmatch(r"((?:\w+::)*[A-Z]\w*)(?:::<.*>)?::(\w+)", s)):
                return f"{m[1]}!{m[2]}"
            if self.lang == "Python" and re.fullmatch(r"(?:\w+\.)*[A-Z]\w*", s):
                return s
            if self.lang == "Rust" and fn is not None and fn.type == "field_expression" and fn.named_children and re.search(r"\.(?:unwrap|expect|context|with_context)$", s):
                return self._made(fn.named_children[0])
        return ""

    def _fields(self, root) -> None:
        stack = [(root, "")]
        while stack:
            n, owner = stack.pop()
            t = n.type
            if t in _TYPES[self.lang]:
                owner = self.text(n.child_by_field_name("name")) or owner
            if self.lang == "Java" and owner:  # the type parameters of the types around
                up, self.generic = n, set()
                while up is not None and t == "field_declaration":
                    self.generic |= self._generics(up)
                    up = up.parent
            if t in ("field_declaration", "public_field_definition", "property_signature"):
                name = n.child_by_field_name("name") or n.child_by_field_name("declarator")
                ty = n.child_by_field_name("type")
                if ty is not None and owner:
                    for nm in re.findall(r"[\w$]+", self.text(name))[:1]:
                        self._field(owner, nm, self._bare(self.text(ty)))
                elif t == "public_field_definition" and owner and n.child_by_field_name("value") is not None:
                    self._field(owner, self.text(name), self._made(n.child_by_field_name("value")))
            if self.lang == "JS" and t == "required_parameter" and n.child_by_field_name("type") is not None and any(c.type == "accessibility_modifier" for c in n.children):
                self._field(owner, self.text(n.child_by_field_name("pattern")), self._bare(self.text(n.child_by_field_name("type"))))
            if t in ("assignment", "assignment_expression") and owner:
                m = re.fullmatch(r"(?:self|this)\.([\w$]+)", self.text(n.child_by_field_name("left")))
                right, ty = n.child_by_field_name("right"), n.child_by_field_name("type")
                body = n.parent.parent if n.parent is not None else None
                if self.lang == "Python" and ty is not None and not m and body is not None and body.parent is not None and body.parent.type == "class_definition":
                    self._field(owner, self.text(n.child_by_field_name("left")), self._bare(self.text(ty)))  # a name with a type in the body of the class
                elif self.lang == "Python" and not m and right is not None and body is not None and body.parent is not None and body.parent.type == "class_definition" and self.text(right) not in _NOTHING:
                    self.x.hidden.add((self.f.path, owner, self.text(n.child_by_field_name("left"))))
                if m and self.text(right) not in _NOTHING:
                    self._field(owner, m[1], self._bare(self.text(ty)) if ty is not None else self._made(right) or self._of_parameter(n, right))
            stack += [(c, owner) for c in n.named_children]

    def _generics(self, n) -> set[str]:
        k = n.child_by_field_name("type_parameters") if self.lang == "Java" and (n.type in _TYPES["Java"] or n.type in _FUNCTIONS["Java"]) else None
        return {self.text(p.named_children[0]) for p in k.named_children if p.type == "type_parameter" and p.named_children} if k is not None else set()

    def _field(self, owner: str, name: str, made: str) -> None:
        self.x.fields[owner, name].add((made or MANY, self.f.path))

    def _of_parameter(self, n, right) -> str:
        """self.store = store, with the type of the parameter."""
        if right is None or right.type != "identifier":
            return ""
        while n is not None and n.type not in _FUNCTIONS[self.lang]:
            n = n.parent
        return self._params(n).get(self.text(right), "") if n is not None else ""

    # ------------------------------------------------ names that a function binds

    def _idents(self, n, skip=None) -> list[str]:
        if n is None:
            return []
        out, stack = [], [n]
        while stack:
            c = stack.pop()
            if skip is not None and c == skip:
                continue
            if c.type in ("identifier", "shorthand_property_identifier_pattern", "shorthand_field_identifier"):
                out.append(self.text(c))
            elif c.type not in ("type_identifier", "type", "type_annotation", "default_parameter") or c is n:
                stack += c.named_children
            if c.type == "default_parameter" and c is not n:
                stack.append(c.child_by_field_name("name"))
        return out

    def _params(self, n) -> dict[str, str]:
        out: dict[str, str] = {}
        ps = n.child_by_field_name("parameters")
        rows = list(ps.named_children) if ps is not None else []
        if (one := n.child_by_field_name("parameter")) is not None:
            rows.append(one)
        if (rec := n.child_by_field_name("receiver")) is not None:
            rows += rec.named_children
        for p in rows:
            ty = p.child_by_field_name("type")
            nm = p.child_by_field_name("pattern") or p.child_by_field_name("name")
            if p.type in ("default_parameter", "assignment_pattern"):
                nm = p.child_by_field_name("name") or p.child_by_field_name("left")
            names = [self.text(x) for x in p.children_by_field_name("name")] if self.lang == "Go" else self._idents(nm) if nm is not None else self._idents(p, ty)
            simple = len(names) == 1 and ty is not None and p.type not in ("list_splat_pattern", "dictionary_splat_pattern", "spread_parameter")
            for x in names:
                out[x.removeprefix("mut ")] = self._bare(self.text(ty)) if simple or (self.lang == "Go" and ty is not None) else ""
        return out

    def _bind(self, name: str, made: str) -> None:
        s = self.scopes[-1]
        if not re.fullmatch(r"[\w$]+", name) or (len(self.scopes) == 1 and not made and name not in s):
            return  # an untyped name of the file is not a shadow: functions live there too
        s[name] = made if name not in s or s[name] == made else ""  # two types are none

    def _python_locals(self, n) -> dict[str, str]:
        """A name that a Python function assigns is local in all of it, also before the assignment."""
        out: dict[str, str] = {}
        stack = list((n.child_by_field_name("body") or n).named_children)
        while stack:
            c = stack.pop()
            if c.type in ("function_definition", "class_definition"):
                continue
            if c.type in ("assignment", "for_statement", "for_in_clause", "named_expression"):
                for x in self._idents(c.child_by_field_name("left") or c.child_by_field_name("name")) if not re.search(r"[.\[]", self.text(c.child_by_field_name("left"))) else []:
                    out[x] = ""
            elif c.type == "as_pattern_target":
                for x in self._idents(c):
                    out[x] = ""
            stack += c.named_children
        return out

    # ------------------------------------------------ the walk

    def _is_test(self, n) -> bool:
        if self.lang == "Rust":
            p = n.prev_named_sibling
            while p is not None and p.type in ("attribute_item", "line_comment", "block_comment"):
                if p.type == "attribute_item" and _RUST_TEST.match(self.text(p)):
                    return True
                p = p.prev_named_sibling
        return False

    def _walk(self, n, owner: str, fn: int, test: bool) -> None:
        for c in n.named_children:
            self._node(c, owner, fn, test)

    def _inside(self, node, scope: dict[str, str], owner: str, fn: int, test: bool) -> None:
        self.scopes.append(scope)
        self._walk(node, owner, fn, test)
        self.scopes.pop()

    def _function(self, c, body, name: str, owner: str, test: bool, kind: str = "") -> None:
        outside = self.lang == "Java" and not self.given and not self.bound and len(self.scopes) == 1
        if outside and (inner := c.child_by_field_name("body")) is not None:
            self.bound, self.given = bound("Java", self.text(inner)), set(self._params(c))
        self._function_(c, body, name, owner, test, kind)
        if outside:
            self.bound, self.given = Counter(), set()

    def _function_(self, c, body, name: str, owner: str, test: bool, kind: str) -> None:
        made = self._def(c, name, owner, kind or ("method" if owner else "function"), test)
        self.x.defs[made].held = kind == "held"
        if kind == "held":
            self.x.defs[made].kind = "function"
        scope = self._params(body)
        before = self.fresh
        if self.lang == "Python":
            # A name that the function assigns is local from its start, and gets a type at its first assignment.
            own = self._python_locals(body)
            self.fresh = set(own) - set(scope)
            scope = {**own, **scope}
        self.bodies += [c.id, body.id]
        self._inside(body, scope, owner, made, test)
        del self.bodies[-2:]
        self.fresh = before

    fresh: set[str] = set()

    def _node(self, c, owner: str, fn: int, test: bool) -> None:
        t, L = c.type, self.lang
        if L == "Rust" and t in ("mod_item", "function_item", "impl_item", "struct_item", "use_declaration", "const_item", "static_item", "enum_item", "trait_item") and not test and self._is_test(c):
            self.x.test_lines[self.f.path] += c.end_point[0] - c.start_point[0] + 1
            test = True
        if t in _FUNCTIONS[L]:
            mine = owner
            if L == "Go" and t == "method_declaration":
                m = re.search(r"\*?\s*(\w+)\s*(?:\[[^\]]*\])?\s*\)$", self.text(c.child_by_field_name("receiver")))
                mine = m[1] if m else ""
            if L == "JS" and t == "method_definition" and c.parent is not None and c.parent.type == "object":
                self._function(c, c, self.text(c.child_by_field_name("name")), "", test, "held")  # export default { fetch() {} }
                return
            more = self._generics(c) - self.generic
            self.generic |= more
            self._function(c, c, self.text(c.child_by_field_name("name")), mine, test)
            self.generic -= more
            return
        if L == "Java" and t == "class_body" and c.parent is not None and c.parent.type == "object_creation_expression":
            name = f"(nameless {c.start_point[0] + 1}:{c.start_point[1]})"  # a type without a name has its own this
            self.chain.append(name)
            self._walk(c, name, fn, test)
            self.chain.pop()
            return
        if L == "Java" and t == "block" and len(self.scopes) > 1:  # a name of a block ends with it
            self._inside(c, {}, owner, fn, test)
            return
        if t in _TYPES[L]:
            name = self.text(c.child_by_field_name("name"))
            open_ = t in _OPEN or (L == "Go" and c.child_by_field_name("type") is not None and c.child_by_field_name("type").type == "interface_type")
            open_ = open_ or (L == "Java" and re.search(r"\babstract\b", self.text(c)[:200].split("{")[0])) or (L == "Python" and re.search(r"\((?:[^)]*\b)?(?:ABC|Protocol)\b", self.text(c)[:200].split(":")[0]))
            self._def(c, name, "", "interface" if open_ else "class", test)
            self.x.bases[self.f.path, name] += self._bases(c)
            more = self._generics(c) - self.generic
            self.generic |= more
            self.chain.append(name)
            self._walk(c, name, fn, test)
            self.chain.pop()
            self.generic -= more
            return
        if t == "impl_item":
            self._walk(c, self._bare(self.text(c.child_by_field_name("type"))).split("::")[-1], fn, test)
            return
        if L == "Python" and t == "lambda":
            if params := c.child_by_field_name("parameters"):
                self._walk(params, owner, fn, test)
            return
        if L == "Python" and t == "generator_expression":
            # Creating a generator evaluates only the outermost iterable.
            first = next((k for k in c.named_children if k.type == "for_in_clause"), None)
            if first and (iterable := first.child_by_field_name("right")):
                self._node(iterable, owner, fn, test)
            return
        if t in _LAMBDA:
            self._inside(c, self._params(c), owner, fn, test)
            return
        if t in ("const_item", "static_item", "macro_definition"):
            self._def(c, self.text(c.child_by_field_name("name")), "", "const" if t != "macro_definition" else "macro", test)
        elif L == "JS" and t in ("variable_declarator", "public_field_definition", "field_definition", "pair"):
            v = c.child_by_field_name("value")
            nm = c.child_by_field_name("name") or c.child_by_field_name("property") or c.child_by_field_name("key")
            if v is not None and v.type in _LAMBDA and nm is not None and nm.type in ("identifier", "property_identifier", "private_property_identifier"):
                mine = owner if t in ("public_field_definition", "field_definition") else ""
                self._function(c, v, self.text(nm), mine, test, "" if t != "pair" else "held")
                return
            if t == "variable_declarator" and nm is not None and nm.type == "identifier" and self._settled(c, fn) and (inner := self._wrapped(v)) is not None:
                self._around(v, inner, owner, fn, test)
                self._function(c, inner, self.text(nm), "", test)
                return
            if t == "variable_declarator" and nm is not None:
                self._call(c, owner, fn, test)
                self._walk(c, owner, fn, test)
                ty = c.child_by_field_name("type")
                if nm.type == "identifier":
                    self._bind(self.text(nm), self._bare(self.text(ty)) if ty is not None else self._made(v))
                    if fn < 0 and self.text(nm).isupper():
                        self._def(c, self.text(nm), "", "const", test)
                else:
                    for x in self._idents(nm):
                        self._bind(x, "")
                return
        elif L == "Python" and t == "assignment":
            left, ty = c.child_by_field_name("left"), c.child_by_field_name("type")
            self._walk(c, owner, fn, test)
            if left is not None and left.type == "identifier":
                name, made = self.text(left), self._bare(self.text(ty)) if ty is not None else self._made(c.child_by_field_name("right"))
                if fn < 0 and not owner and name in self.imports and c.child_by_field_name("right") is not None and self.text(c.child_by_field_name("right")) not in _NOTHING:
                    self.imports[name] = MANY  # an import and an assignment, for example one for each platform
                if name in self.fresh and len(self.scopes) > 1:  # the first assignment that the walk meets
                    self.fresh = self.fresh - {name}
                    self.scopes[-1][name] = made
                else:
                    self._bind(name, made)
                if fn < 0 and not owner and re.fullmatch(r"_?[A-Z][A-Z0-9_]+", name):
                    self._def(c, name, "", "const", test)
            return
        elif L == "Python" and t == "as_pattern" and c.named_child_count == 2:
            self._walk(c, owner, fn, test)
            name, made = self.text(c.named_children[1]), self._made(c.named_children[0])
            if name in self.fresh and len(self.scopes) > 1:
                self.fresh = self.fresh - {name}
                self.scopes[-1][name] = made
            else:
                self._bind(name, made)
            return
        elif L == "Rust" and t == "let_declaration":
            self._walk(c, owner, fn, test)
            nm, ty = c.child_by_field_name("pattern"), c.child_by_field_name("type")
            names = self._idents(nm)
            for x in names:
                self._bind(x, (self._bare(self.text(ty)) if ty is not None else self._made(c.child_by_field_name("value"))) if len(names) == 1 and nm.type in ("identifier", "mut_pattern") else "")
            return
        elif L == "Rust" and t in ("match_arm", "let_condition", "for_expression"):
            for x in self._idents(c.child_by_field_name("pattern")):
                if x[:1].islower():
                    self._bind(x, "")
        elif L == "Go" and t in ("short_var_declaration", "var_spec", "range_clause"):
            self._walk(c, owner, fn, test)
            left, right = c.child_by_field_name("left") or c.child_by_field_name("name"), c.child_by_field_name("right") or c.child_by_field_name("value")
            ty, names = c.child_by_field_name("type"), self._idents(left) or [self.text(left)]
            first = right.named_children[0] if right is not None and right.named_children else None
            for k, x in enumerate(names):
                self._bind(x, "" if k or t == "range_clause" else self._bare(self.text(ty)) if ty is not None else self._made(first))
            return
        elif L == "Java" and t == "local_variable_declaration":
            self._walk(c, owner, fn, test)
            ty = self._bare(self.text(c.child_by_field_name("type")))
            for d in c.children_by_field_name("declarator"):
                self._bind(self.text(d.child_by_field_name("name")), ty if ty != "var" else self._made(d.child_by_field_name("value")))
            return
        elif L == "Java" and t in ("enhanced_for_statement", "resource") and c.child_by_field_name("name") is not None:
            ty = self._bare(self.text(c.child_by_field_name("type")))
            self._bind(self.text(c.child_by_field_name("name")), ty if ty != "var" else self._made(c.child_by_field_name("value")) if t == "resource" else "")
        elif t in ("catch_clause", "enhanced_for_statement", "for_in_statement"):
            for k in ("parameter", "name", "left"):
                for x in self._idents(c.child_by_field_name(k)):
                    self._bind(x, "")
        if t in ("use_declaration", "import_statement", "import_from_statement", "import_spec", "import_declaration", "future_import_statement"):
            return
        self._call(c, owner, fn, test)
        self._walk(c, owner, fn, test)

    def _settled(self, c, fn: int) -> bool:
        """A const of the file, or of the body of the function around it. In a block or in a callback, its name is only there."""
        line = c.parent
        if line is None or line.type != "lexical_declaration" or not self.text(line.children[0]) == "const":
            return False
        up = line.parent
        if fn < 0:
            return up is not None and up.type in ("program", "export_statement")
        return up is not None and up.parent is not None and up.parent.id in self.bodies[-2:]

    def _wrapped(self, v):
        """The function in memo(() => ...), Effect.fn("name")(function* () ...), or forwardRef(function Row() ...). A call such as items.map(x => ...) makes a value, and no function."""
        for _ in range(3):
            if v is None or v.type != "call_expression":
                return None
            f, args = v.child_by_field_name("function"), v.child_by_field_name("arguments")
            kids = args.named_children if args is not None else []
            while f is not None and f.type == "call_expression":  # Effect.fn("name")(...)
                f = f.child_by_field_name("function")
            name = self.text(f.child_by_field_name("property") if f is not None and f.type == "member_expression" else f)
            if f is None or f.type not in ("identifier", "member_expression") or any(k.type == "call_expression" for k in f.named_children):
                return None
            lambdas = [k for k in kids if k.type in _LAMBDA]
            if len(lambdas) == 1:
                return lambdas[0] if lambdas[0].type == "generator_function" or _WRAPPER.fullmatch(name) else None
            inner = [k for k in kids if k.type == "call_expression"]
            v = inner[0] if len(inner) == 1 and not lambdas and _WRAPPER.fullmatch(name) else None
        return None

    def _around(self, v, inner, owner: str, fn: int, test: bool) -> None:
        """The calls of the wrappers, and what else they get."""
        self._call(v, owner, fn, test)
        for k in v.named_children:
            for a in k.named_children if k.type == "arguments" else [k]:
                if a.id == inner.id:
                    continue
                if a.type == "call_expression" and a.start_byte <= inner.start_byte and inner.end_byte <= a.end_byte:
                    self._around(a, inner, owner, fn, test)
                else:
                    self._node(a, owner, fn, test)

    def _bases(self, c) -> list[str]:
        """What a class extends, in order. A type that cannot be read is "?", and it can have any method."""
        L = self.lang
        if L == "Python":
            rows = [a for a in (c.child_by_field_name("superclasses").named_children if c.child_by_field_name("superclasses") is not None else []) if a.type not in ("keyword_argument", "comment")]
        elif L == "JS":
            heads = [h for h in c.named_children if h.type == "class_heritage"]
            kids = [k for h in heads for k in h.named_children]
            ext = [k for k in kids if k.type == "extends_clause"]
            rows = [e.named_children[0] for e in ext if e.named_children] or [k for k in kids if k.type not in ("implements_clause", "extends_clause")]
        elif L == "Java":
            s = c.child_by_field_name("superclass")
            rows = s.named_children[:1] if s is not None else []
        elif L == "Go":
            t = c.child_by_field_name("type")
            rows = [f.child_by_field_name("type") for k in (t.named_children if t is not None and t.type == "struct_type" else []) for f in k.named_children if f.type == "field_declaration" and f.child_by_field_name("name") is None]
        else:
            return []
        return [self._bare(self.text(r)) or MANY for r in rows]

    def _local(self, name: str) -> bool:
        return any(name in s for s in self.scopes[1:])

    def _call(self, c, owner: str, fn: int, test: bool) -> None:
        t, L = c.type, self.lang
        name = qual = ""
        form = "free"
        at = None
        if t in ("call_expression", "call") or (L == "Java" and t == "method_invocation") or t in ("new_expression", "object_creation_expression"):
            if t == "method_invocation":
                o, at = c.child_by_field_name("object"), c.child_by_field_name("name")
                name, qual, form = self.text(at), self.text(o), "method" if o is not None else "free"
            elif t in ("new_expression", "object_creation_expression"):
                at = c.child_by_field_name("constructor") or c.child_by_field_name("type")
                full = self._bare(self.text(at))
                name, qual, form = re.split(r"::|\.", full)[-1], full, "new"
            else:
                g = c.child_by_field_name("function")
                if g is not None and g.type == "generic_function":
                    g = g.child_by_field_name("function")
                if g is None:
                    return
                at = g
                if g.type == "identifier":
                    name = self.text(g)
                    qual = MANY if self._local(name) else ""
                elif g.type == "scoped_identifier":
                    name, qual, form = self.text(g.child_by_field_name("name")), self.text(g.child_by_field_name("path")), "path"
                    at = g.child_by_field_name("name")
                elif g.type in ("field_expression", "attribute", "member_expression", "selector_expression"):
                    at = g.child_by_field_name("field") or g.child_by_field_name("attribute") or g.child_by_field_name("property")
                    o = g.child_by_field_name("value") or g.child_by_field_name("object") or g.child_by_field_name("operand")
                    name, qual, form = self.text(at), self.text(o), "method"
                else:
                    return
            line = at.start_point[0] + 1 if at is not None else c.start_point[0] + 1
            if name and not test and re.fullmatch(r"[\w$#]+", name):
                made = self.x.add_call(fn, self.f.path, line, name, self._receiver(qual, owner) if form == "method" else qual, form)
                made.space, made.outer = self.space, ".".join(self.chain)
                if L == "Java" and (args := c.child_by_field_name("arguments")) is not None:
                    made.n = sum("comment" not in a.type for a in args.named_children)
        elif L == "Rust" and t == "macro_invocation" and not test:
            # A macro hides its arguments from the tree, so the calls in it are read from the tokens.
            kids = list(c.named_children[-1].children) if c.named_children and c.named_children[-1].type == "token_tree" else []
            stack = [kids]
            while stack:
                ks = stack.pop()
                for i, k in enumerate(ks):
                    if k.type == "token_tree":
                        stack.append(list(k.children))
                    nxt = ks[i + 1] if i + 1 < len(ks) else None
                    if k.type == "identifier" and nxt is not None and nxt.type == "token_tree" and self.text(nxt).startswith("(") and not (i and self.text(ks[i - 1]) == ".") and not self._local(self.text(k)):
                        q = self.text(ks[i - 2]) if i >= 2 and self.text(ks[i - 1]) == "::" else ""
                        if i >= 3 and q and self.text(ks[i - 3]) == "::":
                            continue  # a longer path: not read from tokens
                        self.x.calls.append(Call(fn, self.f.path, k.start_point[0] + 1, self.text(k), q, "path" if q else "free"))
        elif t in ("jsx_opening_element", "jsx_self_closing_element") and not test:
            nm = c.child_by_field_name("name")
            if nm is not None and nm.type == "identifier" and self.text(nm)[:1].isupper() and not self._local(self.text(nm)):
                self.x.calls.append(Call(fn, self.f.path, nm.start_point[0] + 1, self.text(nm), "", "free"))

    def _receiver(self, qual: str, owner: str) -> str:
        q = re.sub(r"\s+|\.await\b|\?|!$|^await\b", "", qual)
        if q in ("self", "this", "cls"):
            return f"self:{owner}" if owner else MANY
        if q in ("super()", "super"):
            return f"super:{owner}" if owner else MANY
        if m := re.fullmatch(r"(?:self|this)\.([\w$]+)", q):
            return f"self:{owner}|{m[1]}" if owner else MANY
        if m := re.fullmatch(r"([\w$]+)(?:\.([\w$]+))?", q):
            for s in reversed(self.scopes):
                if m[1] in s:
                    sure = s[m[1]] and (self.lang != "Java" or self.bound[m[1]] + (m[1] in self.given) <= 1)
                    return f"@{s[m[1]]}" + (f"|{m[2]}" if m[2] else "") if sure else MANY
            if self.bound[m[1]]:
                return MANY
            if self.lang == "Java" and owner and not m[2]:
                return f"field:{owner}|{m[1]}"  # perhaps a field without this: another file can say so
            return q
        return q if re.fullmatch(r"[\w$]+(?:\.[\w$]+)+", q) else MANY

    # ------------------------------------------------ imports

    def _imports(self, root) -> None:
        stack = [root]
        while stack:
            n = stack.pop()
            if n.type in ("use_declaration", "import_statement", "import_from_statement", "import_spec", "import_declaration", "export_statement"):
                if not (self.lang == "Rust" and self._in_test(n)):
                    self._import(n)
            if n.type == "variable_declarator" and self.lang == "JS":
                v, nm = n.child_by_field_name("value"), n.child_by_field_name("name")
                if v is not None and nm is not None and (m := re.match(r"(?:await\s+)?(?:require|import)\(\s*['\"]([^'\"]+)", self.text(v)[:200])):
                    for a, _, b in (s.strip().partition(":") for s in self.text(nm).strip("{} ").split(",")):
                        self._from((b or a).strip(), m[1] + ("#" + a.strip() if self.text(nm).startswith("{") else "#*"))
            stack += n.named_children

    def _in_test(self, n) -> bool:
        while n is not None:
            if n.type == "mod_item" and self._is_test(n):
                return True
            n = n.parent
        return False

    def _from(self, local: str, origin: str) -> None:
        if local:
            self.imports[local] = origin if self.imports.get(local, origin) == origin else MANY

    def _import(self, c) -> None:
        L, s = self.lang, self.text(c)
        if L == "Rust":
            for path, local in _use_tree(re.sub(r"^\s*(?:pub(?:\([^)]*\))?\s+)?use\s+|;\s*$", "", s)):
                self._from(local, path)
        elif L == "Python":
            if m := re.match(r"from\s+([.\w]+)\s+import\s+(.*)$", s, re.DOTALL):
                for part in re.sub(r"[()\\\n]|#[^\n]*", " ", m[2]).split(","):
                    a, _, b = part.strip().partition(" as ")
                    if a.strip() == "*":
                        self._from(f"*{m[1]}", m[1] + "#*")
                    elif a:
                        self._from((b or a).strip(), m[1] + "#" + a.strip())
            else:
                for part in re.sub(r"^import\s+", "", s).split(","):
                    a, _, b = part.strip().partition(" as ")
                    self._from((b or a.split(".")[0]).strip(), (a if b else a.split(".")[0]).strip() + "#*")
        elif L == "JS":
            src = c.child_by_field_name("source")
            if src is None:
                return
            path = self.text(src).strip("'\"`")
            head = s[: s.rfind(self.text(src))]
            for m in re.finditer(r"\*\s+as\s+([\w$]+)", head):
                self._from(m[1], path + "#*")
            if re.match(r"export\s+\*\s+from", head):
                self._from(f"*{path}", path + "#*")
            if m := re.search(r"\{([^}]*)\}", head, re.DOTALL):
                for part in m[1].split(","):
                    a, _, b = re.sub(r"^\s*type\s+", "", part.strip()).partition(" as ")
                    if a:
                        self._from((b or a).strip(), path + "#" + a.strip())
            if m := re.match(r"import\s+(?:type\s+)?([\w$]+)\s*(?:,|from)", head):
                self._from(m[1], path + "#default")
        elif L == "Go" and c.type == "import_spec":
            path = self.text(c.child_by_field_name("path")).strip('"`')
            self._from(self.text(c.child_by_field_name("name")) or re.sub(r"^v\d+$", "", path.rsplit("/", 1)[-1]) or path.split("/")[-2], path + "#*")
        elif L == "Java":
            if m := re.match(r"import\s+(static\s+)?([\w.]+)\.\*\s*;", s):
                self._from(f"*{m[2]}", ("static " if m[1] else "") + m[2])
            elif m := re.match(r"import\s+(static\s+)?([\w.]+)\s*;", s):
                self._from(m[2].rsplit(".", 1)[-1], (m[2].rsplit(".", 1)[0] if m[1] else m[2]))


def _symbol(origin: str) -> str:
    return origin.rpartition("#")[2] if "#" in origin else ""


def _use_tree(s: str, base: str = "") -> list[tuple[str, str]]:
    """use a::{b, c::d as e}; gives (a::b, b) and (a::c::d, e)."""
    s = s.strip()
    out: list[tuple[str, str]] = []
    m = re.match(r"((?:[\w]+::)*)\{(.*)\}$", s, re.DOTALL)
    if m:
        depth, cur = 0, ""
        for ch in m[2] + ",":
            if ch == "," and not depth:
                if cur.strip():
                    out += _use_tree(cur, base + m[1])
                cur = ""
            else:
                depth += (ch == "{") - (ch == "}")
                cur += ch
        return out
    a, _, b = s.partition(" as ")
    a = (base + a.strip()).removesuffix("::self")
    last = a.rsplit("::", 1)[-1]
    return [(a, (b or last).strip())] if last != "*" else [(a, "*" + a)]


# ---------------------------------------------------------------- which definition a call means

_PLAIN = {"crate", "self", "super", "src", "lib", "mod", "main"}
_COMMON = set("new get set len push pop insert iter map clone into from default next is_empty as_str to_string unwrap expect collect join send recv lock read write open path find contains extend as_ref display context filter remove parse run flush drop close load store start stop wait append add update keys values items split strip format encode decode copy sort index count replace exists mkdir text json data name log error info debug warn warning print call apply bind then catch finally forEach reduce some every includes slice splice concat toString valueOf on off emit once end exit main test match exec search accept connect bind listen status state result value key id type size to_owned to_vec as_bytes as_deref cmp eq hash fmt fold zip chain take skip last first min max sum abs all any lower upper execute line fetch commit resolve clear reset delete put post query record build create feed".split())
_STDLIB = set(sys.stdlib_module_names)


class _Resolver:
    def __init__(self, x: Index, r: Repo) -> None:
        self.x, self.r = x, r
        self._around: dict[str, dict[int, Def | None]] = {}
        self.at: Call | None = None  # the call that is looked at
        family = {"TypeScript": "JS", "TSX": "JS", "JavaScript": "JS", **grammars.FAMILY}
        self.lang = {f.path: family.get(f.lang, f.lang) for f in r.files}
        self.paths = {f.path for f in r.files if f.kind in ("source", "example", "test", "generated")}
        self.folder = {p: os.path.dirname(p) for p in self.paths}
        self.source = {f.path: f.kind == "source" for f in r.files}
        self.modules: dict[str, list[str]] = defaultdict(list)
        for p in self.paths:
            if p.endswith(".py"):
                self.modules[PurePosixPath(p).stem].append(p)
        self.by: dict[tuple[str, str], list[Def]] = defaultdict(list)
        self.by_file: dict[tuple[str, str], list[Def]] = defaultdict(list)
        self.by_owner: dict[tuple[str, str, str], list[Def]] = defaultdict(list)
        self.classes: dict[tuple[str, str], list[Def]] = defaultdict(list)
        self.in_path: dict[str, list[Def]] = defaultdict(list)
        for d in x.defs:
            if d.test:
                continue
            g = self.lang[d.path]
            self.by[g, d.name].append(d)
            self.by_file[d.path, d.name].append(d)
            self.in_path[d.path].append(d)
            self.by_owner[g, d.owner, d.name].append(d)
            if d.kind in ("class", "interface"):
                self.classes[g, d.name].append(d)
        self._projects()
        self.more = grammars.More(self)
        new = set(grammars.FAMILY.values())
        self.kin = Hierarchy(
            x, lambda t, c: (self.more.classes(t, c.path, c.space, c.outer) if self.lang[c.path] in new else self.class_of(t, c.path)) if t != MANY else None,
            lambda cs, name: self.more.methods(cs, name) if cs and self.lang[cs[0].path] in new else self.methods(cs, name), lambda p: self.lang[p],
        )
        self.scripts = [f.text for f in r.of("source") if f.lang == "Python" and re.search(rb"^[^#\n]{0,200}\bsys\.path\b", f.data, re.MULTILINE)]
        self.wants = _wants(r)

    def _projects(self) -> None:
        """The names that imports use for the packages of this repository."""
        self.crates: dict[str, str] = {}
        self.alias: dict[str, list[tuple[str, list[str]]]] = {}  # folder with a tsconfig: pattern, and where it leads
        self.npm: dict[str, tuple[str, list[str]]] = {}
        self.go: dict[str, str] = {}
        roots = {""}
        for f in self.r.files:
            q = PurePosixPath(f.path)
            home = "" if str(q.parent) == "." else str(q.parent) + "/"
            if f.kind not in ("config", "source", "other") or not f.data:
                continue
            if q.name == "Cargo.toml" and (m := re.search(r"^\[package\][^\[]*?^name\s*=\s*\"([^\"]+)\"", f.text, re.MULTILINE | re.DOTALL)):
                self.crates[m[1].replace("-", "_")] = home
                if n := re.search(r"^\[lib\][^\[]*?^name\s*=\s*\"([^\"]+)\"", f.text, re.MULTILINE | re.DOTALL):
                    self.crates[n[1]] = home
            elif q.name == "package.json" and (m := re.search(r"^[ \t]{0,4}(?:\{[ \t]{0,4})?\"name\"[ \t]{0,4}:[ \t]{0,4}\"([^\"\n]+)\"", f.text, re.MULTILINE)):
                for k, v in re.findall(r"\"(#[\w@/*.-]{1,120})\"\s{0,40}:\s{0,40}(?:\{[^{}]{0,400}?)?\"\./([\w@/*.-]{1,200})\"", f.text):  # the imports of a package
                    self.alias.setdefault(home.rstrip("/"), []).append((k, [home + v]))
                self.npm[m[1]] = (home, re.findall(r"\"(?:main|module|import|default|types|source|require)\"\s*:\s*\"\.?/?([^\"]+)\"", f.text))
            elif q.name in ("pyproject.toml", "setup.py", "setup.cfg"):
                roots |= {home, home + "src/", home + "lib/", home + "python/"}
        configs = {f.path: f for f in self.r.files if re.fullmatch(r"(?:ts|js)config[\w.-]*\.json", PurePosixPath(f.path).name) and f.data}
        for p in sorted(configs):
            rows = _tsconfig(configs, p)
            if rows:
                self.alias.setdefault(os.path.dirname(p), []).extend(rows)
        for f in self.r.files:
            if PurePosixPath(f.path).name == "go.mod" and f.data and (m := re.search(r"^module\s+(\S+)", f.text, re.MULTILINE)):
                self.go[m[1]] = f.path[: -len("go.mod")]
        self.roots = roots

    # ------------------------------------------------ modules

    def crate(self, p: str) -> str:
        return max((h for h in self.crates.values() if p.startswith(h)), key=len, default="")

    def near(self, a: str, b: str) -> bool:
        """Can b hold methods of a type of a? The same file, package, or crate, by language."""
        g = self.lang[a]
        return a == b or (g == "Go" and self.folder[a] == self.folder[b]) or (g == "Rust" and self.crate(a) == self.crate(b))

    def py_files(self, mod: str, ctx: str) -> list[str]:
        if mod.startswith("."):
            up = len(mod) - len(mod.lstrip("."))
            parents = PurePosixPath(ctx).parents
            if up > len(parents):
                return []
            base = "" if str(parents[up - 1]) == "." else str(parents[up - 1]) + "/"
            stems = [base + mod.lstrip(".").replace(".", "/")]
        else:
            if mod.split(".")[0] in _STDLIB:
                return []
            local = {("" if str(q) == "." else str(q) + "/") for q in PurePosixPath(ctx).parents}
            local = {d for d in local if f"{d}__init__.py" not in self.paths}  # a package is not on the path, and a folder of scripts is
            stems = [d + mod.replace(".", "/") for d in [*self.roots, *local]]
            if self.scripts and "." not in mod and mod.lower() not in self.wants and not any(s + e in self.paths for s in stems for e in (".py", "/__init__.py")):
                # The project puts its own folders on the path, so a name can be a file of another folder.
                far = [p for p in self.modules.get(mod, []) if self.source.get(p) and f"{self.folder[p]}/__init__.py" not in self.paths]
                # The code that changes the path must name the folder.
                return far if len(far) == 1 and any(re.search(rf"[\"'/]{re.escape(PurePosixPath(self.folder[far[0]]).name)}[\"'/]", s) for s in self.scripts) else []
        return list(dict.fromkeys(q for s in stems for q in (s.rstrip("/") + ".py", f"{s.rstrip('/')}/__init__.py" if s else "__init__.py", s.rstrip("/") + ".pyi") if q in self.paths))

    def js_file(self, path: str, ctx: str) -> str:
        def pick(stem: str) -> str:
            stem = os.path.normpath(stem).replace(os.sep, "/")
            bare = re.sub(r"\.[cm]?[jt]sx?$", "", stem)
            for e in (".ts", ".tsx", ".mts", ".js", ".mjs", ".jsx", ".cjs", ".cts", ".d.ts", "/index.ts", "/index.tsx", "/index.js", "/index.mjs"):
                if bare + e in self.paths:
                    return bare + e
            return stem if stem in self.paths else ""
        if path.startswith("."):
            return pick(os.path.join(os.path.dirname(ctx), path))
        home = os.path.dirname(ctx)
        while True:  # the nearest tsconfig that names this path
            for pattern, goals in sorted(self.alias.get(home, []), key=lambda x: -len(x[0])):
                head, star, tail = pattern.partition("*")
                if path == pattern or (star and path.startswith(head) and path.endswith(tail) and len(path) >= len(head) + len(tail)):
                    rest = path[len(head) : len(path) - len(tail)] if star else ""
                    if got := next((g for goal in goals if (g := pick(goal.replace("*", rest, 1)))), ""):
                        return got
            if not home:
                break
            home = os.path.dirname(home)
        if m := re.match(r"[@~]/(.*)", path):
            homes = sorted({h for h, _ in self.npm.values() if ctx.startswith(h)} | {""}, key=len, reverse=True)
            return next((g for h in homes for s in ("src/", "") if (g := pick(h + s + m[1]))), "")
        for name, (home, mains) in self.npm.items():
            if path == name:
                return next((g for s in [*mains, "src/index", "index", "src/main"] if (g := pick(home + s))), "")
            if path.startswith(name + "/"):
                rest = path[len(name) + 1 :]
                return next((g for s in ("", "src/") if (g := pick(home + s + rest))), "")
        return ""

    def child(self, seg: str, ctx: str) -> bool:
        """Does this Rust file have a module of this name?"""
        d, stem = os.path.dirname(ctx), PurePosixPath(ctx).stem
        base = d if stem in ("main", "lib", "mod") else f"{d}/{stem}".lstrip("/")
        return any(q in self.paths for q in (f"{base}/{seg}.rs".lstrip("/"), f"{base}/{seg}/mod.rs".lstrip("/")))

    def lookup(self, ctx: str, origin: str, want: str, pool: list[Def] | None = None, depth: int = 0) -> list[Def]:
        """The definitions with this name that an import leads to. Empty if it leads to a library."""
        if origin == MANY or depth > 5:
            return []
        g = self.lang[ctx]
        cs = self.by.get((g, want), []) if pool is None else pool
        path, _, sym = origin.rpartition("#") if "#" in origin else (origin, "", "")  # a path of JavaScript can start with one
        if g == "Python":
            files = self.py_files(path, ctx)
            if sym and sym not in ("*", want):  # from package import module
                if sub := self.py_files(f"{path}.{sym}" if not path.endswith(".") else path + sym, ctx):
                    return self._in(sub, want, cs, depth)
                return []
            return self._in(files, want, cs, depth)
        if g == "JS":
            goal = self.js_file(path, ctx)
            if not goal:
                return []
            if sym == "default":
                return [d for d in self.in_path[goal] if "export default" in d.sign][:2]
            return self._in([goal], want, cs, depth)
        if g == "Go":
            for mod, home in self.go.items():
                if path == mod or path.startswith(mod + "/"):
                    folder = (home + path[len(mod) + 1 :]).rstrip("/")
                    return [d for d in cs if self.folder[d.path] == folder]
            return []
        if g == "Java":
            path = path.removeprefix("static ")
            return [d for d in cs if ".".join(x for x in (d.space, d.outer, d.name) if x) == path or (d.owner and ".".join(x for x in (d.space, d.outer) if x) == path)]
        return self._rust(ctx, path, want, cs)

    def _in(self, files: list[str], want: str, cs: list[Def], depth: int) -> list[Def]:
        hit = [d for d in cs if d.path in files and not d.owner and not d.held and self.around(d) is None]
        if hit:
            return hit
        for f in files:  # what a package or an index file exports again
            imports = self.x.imports.get(f, {})
            if want in imports:
                real = _symbol(imports[want])
                got = self.lookup(f, imports[want], real if real not in ("", "*", "default") else want, None, depth + 1)
                if got:
                    return got
        for f in files:
            got = [d for k, v in self.x.imports.get(f, {}).items() if k.startswith("*") for d in self.lookup(f, v, want, None, depth + 1)]
            if got:
                return got
        return []

    def _rust(self, ctx: str, path: str, want: str, cs: list[Def]) -> list[Def]:
        segs = [s for s in path.split("::") if s]
        if not segs:
            return []
        imports = self.x.imports.get(ctx, {})
        for _ in range(3):  # an alias of this file
            if segs[0] in imports and imports[segs[0]] not in (MANY, "::".join(segs)) and segs[0] not in ("crate", "self", "super"):
                new = [s for s in imports[segs[0]].split("::") if s] + segs[1:]
                if new == segs:
                    break
                segs = new
            else:
                break
        mine = self.crate(ctx)
        if segs[0] in ("crate", "self", "super") or (segs[0] not in self.crates and (self.child(segs[0], ctx) or self._at_root(segs[0], mine))):
            pool = [d for d in cs if self.crate(d.path) == mine]
        elif segs[0] in self.crates:
            pool = [d for d in cs if self.crate(d.path) == self.crates[segs[0]]]
        else:
            return []  # another crate
        goal = [s for s in segs if s not in _PLAIN and s not in self.crates]
        if goal and goal[-1] == want:
            goal = goal[:-1]
        if not goal:
            return pool
        if segs[0] == "super" and len(goal) == 0:
            return pool
        hit = [d for d in pool if d.owner == goal[-1] or goal[-1] in (*PurePosixPath(d.path).parts[-2:-1], PurePosixPath(d.path).stem)]
        return hit or [d for d in pool if any(s in PurePosixPath(d.path).parts or s == PurePosixPath(d.path).stem for s in goal)]

    def _at_root(self, seg: str, crate: str) -> bool:
        return any(f"{crate}src/{seg}{e}" in self.paths for e in (".rs", "/mod.rs"))

    # ------------------------------------------------ types

    def class_of(self, t: str, ctx: str) -> list[Def] | None:
        """The types of this repository that a type name means in a file. Empty if it is a type of a library, and None if it is not known."""
        t, _, maker = t.partition("!")
        g = self.lang[ctx]
        segs = re.split(r"::|\.", t)
        imports = self.x.imports.get(ctx, {})
        name = segs[-1]
        if len(segs) > 1:
            first = segs[0]
            if g == "Rust":
                found = self._rust(ctx, t, name, self.classes.get((g, name), []))
            elif first in imports:
                found = self.lookup(ctx, imports[first], name, self.classes.get((g, name), []))
            else:
                found = [c for c in self.classes.get((g, name), []) if g == "Java" and ".".join(x for x in (c.space, c.outer, c.name) if x) == t]
                if not found and g == "Java":  # Outer.Inner
                    outer = self.class_of(first, ctx) or []
                    found = [c for c in self.classes.get((g, name), []) if any(o.path == c.path and c.outer == ".".join(x for x in (o.outer, *segs[:-1]) if x) for o in outer)]
        elif name in imports:
            if imports[name] == MANY:
                return None
            real = _symbol(imports[name]) or re.split(r"::|\.", imports[name])[-1]
            real = name if real in ("*", "default", "") else real
            found = [d for d in self.lookup(ctx, imports[name], real, self.classes.get((g, real), [])) if d.kind in ("class", "interface")]
        else:
            cands = self.classes.get((g, name), [])
            found = [c for c in cands if c.path == ctx]
            if g == "Java":  # a type in a type has its name alone only there
                chain = self.at.outer.split(".") if self.at is not None and self.at.path == ctx and self.at.outer else []
                found = next((f for i in range(len(chain), -1, -1) if (f := [c for c in found if c.outer == ".".join(chain[:i])])), []) if self.at is not None and self.at.path == ctx else found
                space = next((d.space for d in self.in_path.get(ctx, ())), "")
                found = found or [c for c in cands if not c.outer and c.space == space and (space or self.folder[c.path] == self.folder[ctx])]
            elif g == "Go":
                found = found or [c for c in cands if self.folder[c.path] == self.folder[ctx]]
            elif g in ("JS", "Python") and self.at is not None and self.at.path == ctx:  # a class in a function has its name only there
                found = [c for c in found for h in [self.around(c)] if h is None or h.start <= self.at.line <= h.end]
            if not found:
                found = [c for k, v in imports.items() if k.startswith("*") for c in (self.lookup(ctx, v.removesuffix("::*") if g == "Rust" else v, name, cands) if g in ("Rust", "Python") else self.lookup(ctx, f"{v}.{name}", name, cands) if g == "Java" else [])]
        found = list({c.id: c for c in found}.values())
        if maker and found:
            made = [d for c in found for d in self.by_owner.get((g, c.name, maker), []) if self.near(c.path, d.path)]
            if not made or not all(re.search(rf"->.*\b(?:Self|{re.escape(name)})\b", d.sign) for d in made):
                return None
        return found

    def methods(self, classes: list[Def], name: str) -> list[Def]:
        g = self.lang[classes[0].path] if classes else ""
        return [d for c in classes for d in self.by_owner.get((g, c.name, name), []) if self.near(c.path, d.path) and (g != "Java" or d.outer == ".".join(x for x in (c.outer, c.name) if x))]

    def field(self, owner: str, name: str, ctx: str) -> tuple[str, str] | None:
        got = {(t, p) for t, p in self.x.fields.get((owner, name), set()) if self.lang.get(p) == self.lang[ctx] and self.near(ctx, p)}
        if not got and (me := self.kin.owner(owner, ctx)) is not None:  # a field of a type that it extends, or of the class that joins it
            def of(chain: list[Def | None]) -> set[tuple[str, str]]:
                return {(t, p) for c in chain if c is not None for t, p in self.x.fields.get((c.name, name), set()) if p == c.path}
            got = of(self.kin.chain(me)[1:])
            if not got and self.lang[ctx] == "Python":
                each = [of(self.kin.chain(k)) for k in self.kin.leaves(me)]
                got = set().union(*each) if each and all(each) else set()
        types = {t.partition("!")[0] for t, _ in got}
        if len(types) != 1 or MANY in types:
            return None
        rows = sorted(got)
        if len(rows) > 1 and len({tuple(sorted(d.id for d in self.class_of(t.partition("!")[0], p) or [])) for t, p in rows}) > 1:
            return None  # two files mean two types by one name
        return rows[0]

    # ------------------------------------------------ calls

    def run(self) -> None:
        for c in self.x.calls:
            cs = self.by.get((self.lang[c.path], c.name), [])
            self.at = c
            if not cs or c.qual == MANY and c.form == "free":
                continue
            found, sure = self.more.call(c, cs) if self.lang[c.path] in grammars.FAMILY.values() else self._call(c, cs)
            found = list({d.id: d for d in found}.values())
            if sure and c.n >= 0 and self.lang[c.path] in grammars.OVERLOADS and self.lang[c.path] != "C":
                fits = [d for d in found if d.lo < 0 or d.lo <= c.n <= d.hi or d.kind in ("class", "interface")]
                sure, found = bool(fits), fits or found  # the one with this number of arguments is not here
            found = list({(d.path, d.start): d for d in found}.values())
            if sure and len(found) > 1 and self.lang[c.path] != "C":
                same = [d for d in found if d.path == c.path]
                found = same if len(same) == 1 else found
            if len(found) != 1 or found[0].id == c.caller:
                continue
            d = found[0]
            owner = self.classes.get((self.lang[d.path], d.owner), []) if d.owner else []
            if sure and d.owner and any(k.kind == "interface" and self.near(k.path, d.path) for k in owner):
                sure = False  # what runs can be in another type
            if sure:
                c.to, c.how = d.id, PROVED
            elif c.name not in _COMMON and len(c.name) > 3:
                c.to, c.how = d.id, NAME

    def _call(self, c: Call, cs: list[Def]) -> tuple[list[Def], bool]:
        g, imports = self.lang[c.path], self.x.imports.get(c.path, {})
        methods = [d for d in cs if d.owner]
        if c.form == "new":
            found = self.class_of(c.qual, c.path)
            return [d for d in found or [] if d.kind in ("class", "interface")], True
        if c.form == "free":
            if c.name in imports:
                if imports[c.name] == MANY:
                    return [], False
                real = _symbol(imports[c.name]) or re.split(r"::|\.", imports[c.name])[-1]
                real = c.name if real in ("*", "default", "") else real
                if g == "Java":
                    return [d for d in self.lookup(c.path, imports[c.name], c.name)], True
                mine = [d for d in self.by_file.get((c.path, c.name), []) if not d.owner]
                if mine:
                    return [], False  # an import and a definition with one name
                return [d for d in self.lookup(c.path, imports[c.name], real) if not d.owner], True
            me = self.x.defs[c.caller] if c.caller >= 0 else None
            found = [d for d in self.by_file.get((c.path, c.name), []) if not d.owner or (g == "Java" and me and d.outer == me.outer)]
            # A function in a function can be named only there, and the nearest one is meant.
            near = [(h.start if h else -1, d) for d in found if not d.held for h in [self.around(d)] if h is None or h.start <= c.line <= h.end]
            found = [d for s, d in near if s == max(s for s, _ in near)]
            if not found and g == "Java" and me and me.owner and (mine := self.kin.owner(me.owner, c.path)) is not None:
                found = self.kin.find(mine, c.name)
                if not found and None in self.kin.chain(mine):
                    return [], False  # a type of a library can have it
            elif not found and g == "Java" and me and "(nameless" in me.outer:
                return [], False
            if not found and g == "Go":
                found = [d for d in cs if self.folder[d.path] == self.folder[c.path] and not d.owner]
            if not found and g == "Java":
                found = [d for k, v in imports.items() if k.startswith("*") and v.startswith("static ") for d in self.lookup(c.path, v, c.name)]
            elif not found:
                for k, v in imports.items():
                    if k.startswith("*"):
                        found += [d for d in self.lookup(c.path, v.removesuffix("::*") if g == "Rust" else v, c.name) if not d.owner and (g != "Rust" or not v.startswith("super") or d.path in _parents(c.path))]
            return found, True
        if c.form == "path":
            last = c.qual.split("::")[-1].split("<")[0]
            if last == "Self":
                me = self.x.defs[c.caller].owner if c.caller >= 0 else ""
                return [d for d in self.by_owner.get((g, me, c.name), []) if self.near(c.path, d.path)] if me else [], True
            if last[:1].isupper():
                found = self.class_of(re.sub(r"<.*", "", c.qual), c.path)
                return self.methods(found or [], c.name), True
            return [d for d in self._rust(c.path, c.qual, c.name, cs) if not d.owner], True
        q = c.qual
        if q.startswith("super:"):
            me = self.kin.owner(q[6:], c.path)
            found = self.kin.find(me, c.name, above=True) if me is not None else []
            return (found, True) if found else (methods, False)
        if q.startswith("self:"):
            owner, _, fld = q[5:].partition("|")
            if not fld:
                found = [d for d in self.by_owner.get((g, owner, c.name), []) if self.near(c.path, d.path) and (g != "Java" or d.outer == c.outer)]
                if not found and (me := self.kin.owner(owner, c.path)) is not None:
                    found = self.kin.find(me, c.name) or self.kin.joined(me, c.name)
                if g == "Python" and any(self.near(c.path, p) for _, p in self.x.fields.get((owner, c.name), ())):
                    return found, False  # self.reply = ..., and a method reply
                return (found, True) if found else (methods, False)
            at = self.field(owner, fld, c.path)
            return self._typed(at[0], at[1], c, methods) if at else (methods, False)
        if q.startswith("@"):
            t, _, fld = q[1:].partition("|")
            if fld:
                owners = self.class_of(t, c.path)
                at = self.field(owners[0].name, fld, owners[0].path) if owners and len(owners) == 1 else None
                return self._typed(at[0], at[1], c, methods) if at else (methods, False)
            return self._typed(t, c.path, c, methods)
        if q == MANY:
            return methods, False
        first = q.split(".")[0]
        if first in imports and g != "Rust":
            if imports[first] == MANY:
                return [], False
            rest = q.split(".")[1:]
            if g == "Python" and rest:  # import a.b; a.b.f()
                got = self.lookup(c.path, imports[first].partition("#")[0] + "." + ".".join(rest) + "#*", c.name)
                return [d for d in got if not d.owner], True
            if rest:
                return methods, False
            got = [d for d in self.lookup(c.path, imports[first], c.name) if not d.owner] if imports[first].endswith("#*") or g == "Python" else []
            if got:
                return got, True
            found = self.class_of(first, c.path)
            return (self.methods(found, c.name), True) if found else ([], False)
        if "." not in q and (found := self.class_of(q, c.path)):
            return self.methods(found, c.name), True
        return (methods, False) if not q[:1].isupper() else ([], False)

    def _typed(self, t: str, ctx: str, c: Call, methods: list[Def]) -> tuple[list[Def], bool]:
        found = self.class_of(t, ctx)
        if found is None:
            return methods, False
        if not found:
            return [], False  # a type of a library: not ours
        got = self.methods(found, c.name) or (self.kin.find(found[0], c.name) if len(found) == 1 else [])
        return (got, True) if got else (methods, False)  # from a trait, or from a library

    def around(self, d: Def) -> Def | None:
        """The function that a definition is in."""
        if d.path not in self._around:
            rows, stack, into = sorted(self.in_path[d.path], key=lambda y: (y.start, -y.end)), [], {}
            for y in rows:
                while stack and stack[-1].end < y.start:
                    stack.pop()
                into[y.id] = next((s for s in reversed(stack) if s.kind in ("function", "method") and y.end <= s.end and (s.start < y.start or y.end < s.end)), None)
                stack.append(y)
            self._around[d.path] = into
        return self._around[d.path].get(d.id)


def _wants(r: Repo) -> set[str]:
    """The Python packages that a project installs."""
    out: set[str] = set()
    for f in r.files:
        name, rows = PurePosixPath(f.path).name, []
        if not f.data:
            continue
        if name == "pyproject.toml":
            try:
                t = tomllib.loads(f.text)
                p, poetry = t.get("project", {}), t.get("tool", {}).get("poetry", {})
                rows = [*p.get("dependencies", []), *(x for v in [*p.get("optional-dependencies", {}).values(), *t.get("dependency-groups", {}).values()] for x in v), *poetry.get("dependencies", {}), *(k for v in poetry.get("group", {}).values() for k in v.get("dependencies", {}))]
            except (ValueError, AttributeError, TypeError, RecursionError):
                pass
        elif re.fullmatch(r"requirements[\w.-]*\.(?:txt|in)", name):
            rows = f.text.splitlines()
        out |= {m[1].lower().replace("-", "_") for x in rows if (m := re.match(r"\s*([A-Za-z][\w-]*)", str(x)))}
    return out


def _plain_json(text: str) -> str:
    """JSON with comments and with commas at the end, as JSON."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            out.append(text[i : j + 1])
            i = j + 1
        elif text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
        else:
            if ch in "}]":
                while out and out[-1].isspace():
                    out.pop()
                if out and out[-1] == ",":
                    out.pop()
            out.append(ch)
            i += 1
    return "".join(out)


def _tsconfig(configs: dict[str, File], p: str, seen: set[str] | None = None) -> list[tuple[str, list[str]]]:
    """The path patterns of a tsconfig.json, also from one that it extends. The file is JSON with comments."""
    seen = {p} if seen is None else seen | {p}
    if configs[p].size > 200_000:
        return []
    try:
        t = json.loads(_plain_json(configs[p].text))
        o = t.get("compilerOptions") or {}
        paths, base = o.get("paths") or {}, o.get("baseUrl")
        rows = [(k, [str(x) for x in v]) for k, v in paths.items()] if isinstance(paths, dict) else []
        parents = t.get("extends") or []
    except (ValueError, AttributeError, TypeError, RecursionError):
        return []
    here = os.path.dirname(p)
    at = os.path.join(here, base) if isinstance(base, str) else here
    out = [(k, [os.path.normpath(os.path.join(at, x)).replace(os.sep, "/") for x in v]) for k, v in rows]
    if isinstance(base, str):
        out.append(("*", [os.path.normpath(os.path.join(at, "*")).replace(os.sep, "/")]))
    for e in [parents] if isinstance(parents, str) else parents[:6] if isinstance(parents, list) else []:
        q = os.path.normpath(os.path.join(here, str(e))).replace(os.sep, "/")
        q = next((x for x in (q, q + ".json") if x in configs and str(e).startswith(".")), "")
        if q and q not in seen and len(seen) < 5 and not rows:
            out += _tsconfig(configs, q, seen)
            seen = seen | {q}
    return out


def _parents(p: str) -> set[str]:
    q = PurePosixPath(p)
    return {f"{q.parent}.rs", f"{q.parent}/mod.rs", f"{q.parent}/lib.rs", f"{q.parent}/main.rs"} if q.parent.name else set()
