"""Definitions and calls, from syntax trees. A call is proved, or only fits by name, and the two are never mixed.

Proved means: the import, the path, or the type that the code gives for the receiver leads to the file with the definition. A name
that two imports bind, a parameter with the name of a function, a variable with two types, or a type of a library proves nothing.
"""

from __future__ import annotations

import os
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from .bundle import SkimError
from .repo import File, Repo

PARSED = ("Rust", "Python", "TypeScript", "TSX", "JavaScript", "Go", "Java")
PROVED, NAME = "proved", "name"
MANY = "?"  # a name that the file binds to two things


@dataclass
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

    @property
    def label(self) -> str:
        return f"{self.owner}.{self.name}" if self.owner else self.name


@dataclass
class Call:
    caller: int  # -1 is the body of the file
    path: str
    line: int
    name: str
    qual: str  # what stands before the name: a module, a type, a marker for a known type (@T, self:T, @T|field), "" or "?"
    form: str  # free, path, method, new
    to: int = -1
    how: str = ""


@dataclass
class Index:
    defs: list[Def] = field(default_factory=list)
    calls: list[Call] = field(default_factory=list)
    imports: dict[str, dict[str, str]] = field(default_factory=dict)  # path: local name: where it comes from
    test_lines: Counter = field(default_factory=Counter)
    failed: list[str] = field(default_factory=list)
    fields: dict[tuple[str, str], set[tuple[str, str]]] = field(default_factory=lambda: defaultdict(set))  # (type, field): (its type, the file that says so)


def _parsers() -> dict:
    try:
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
    return {k: Parser(Language(f())) for k, f in raw.items()}


def index(r: Repo) -> Index:
    x = Index()
    parsers = _parsers()
    for f in r.of("source", "example", "test"):
        if f.data and f.lang in parsers:
            try:
                _File(x, f, parsers[f.lang]).run()
            except RecursionError:
                x.failed.append(f.path)
    _Resolver(x, r).run()
    return x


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


class _File:
    def __init__(self, x: Index, f: File, parser) -> None:
        self.x, self.f, self.parser = x, f, parser
        self.lang = "JS" if f.lang in ("TypeScript", "TSX", "JavaScript") else f.lang
        self.imports: dict[str, str] = {}
        # One scope for the file and one for each function: names that code binds there, with the type if the code says it, or "".
        self.scopes: list[dict[str, str]] = [{}]

    def run(self) -> None:
        root = self.parser.parse(self.f.data).root_node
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

    @staticmethod
    def _bare(t: str) -> str:
        """A type with its path, and without references, wrappers, and arguments: &mut Arc<Mutex<db::Store>> is db::Store. Two types are none."""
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
        return t if re.fullmatch(r"[\w$]+(?:(?:::|\.)[\w$]+)*", t) else ""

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
                if m and self.text(right) not in _NOTHING:
                    self._field(owner, m[1], self._bare(self.text(ty)) if ty is not None else self._made(right) or self._of_parameter(n, right))
            stack += [(c, owner) for c in n.named_children]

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
        made = self._def(c, name, owner, kind or ("method" if owner else "function"), test)
        scope = self._params(body)
        before = self.fresh
        if self.lang == "Python":
            # A name that the function assigns is local from its start, and gets a type at its first assignment.
            own = self._python_locals(body)
            self.fresh = set(own) - set(scope)
            scope = {**own, **scope}
        self._inside(body, scope, owner, made, test)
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
            self._function(c, c, self.text(c.child_by_field_name("name")), mine, test)
            return
        if t in _TYPES[L]:
            name = self.text(c.child_by_field_name("name"))
            open_ = t in _OPEN or (L == "Go" and c.child_by_field_name("type") is not None and c.child_by_field_name("type").type == "interface_type")
            open_ = open_ or (L == "Java" and re.search(r"\babstract\b", self.text(c)[:200].split("{")[0])) or (L == "Python" and re.search(r"\((?:[^)]*\b)?(?:ABC|Protocol)\b", self.text(c)[:200].split(":")[0]))
            self._def(c, name, "", "interface" if open_ else "class", test)
            self._walk(c, name, fn, test)
            return
        if t == "impl_item":
            self._walk(c, self._bare(self.text(c.child_by_field_name("type"))).split("::")[-1], fn, test)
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
                self._function(c, v, self.text(nm), mine, test, "" if t != "pair" else "function")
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
        elif t in ("catch_clause", "enhanced_for_statement", "for_in_statement"):
            for k in ("parameter", "name", "left"):
                for x in self._idents(c.child_by_field_name(k)):
                    self._bind(x, "")
        if t in ("use_declaration", "import_statement", "import_from_statement", "import_spec", "import_declaration", "future_import_statement"):
            return
        self._call(c, owner, fn, test)
        self._walk(c, owner, fn, test)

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
                self.x.calls.append(Call(fn, self.f.path, line, name, self._receiver(qual, owner) if form == "method" else qual, form))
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
        if m := re.fullmatch(r"(?:self|this)\.([\w$]+)", q):
            return f"self:{owner}|{m[1]}" if owner else MANY
        if m := re.fullmatch(r"([\w$]+)(?:\.([\w$]+))?", q):
            for s in reversed(self.scopes):
                if m[1] in s:
                    return f"@{s[m[1]]}" + (f"|{m[2]}" if m[2] else "") if s[m[1]] else MANY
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
            if m := re.match(r"import\s+(static\s+)?([\w.]+)\s*;", s):
                self._from(m[2].rsplit(".", 1)[-1], (m[2].rsplit(".", 1)[0] if m[1] else m[2]))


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
        family = {"TypeScript": "JS", "TSX": "JS", "JavaScript": "JS"}
        self.lang = {f.path: family.get(f.lang, f.lang) for f in r.files}
        self.paths = {f.path for f in r.files if f.kind in ("source", "example", "test", "generated")}
        self.folder = {p: os.path.dirname(p) for p in self.paths}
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

    def _projects(self) -> None:
        """The names that imports use for the packages of this repository."""
        self.crates: dict[str, str] = {}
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
            elif q.name == "package.json" and (m := re.search(r"^\s{0,4}\"name\"\s*:\s*\"([^\"]+)\"", f.text, re.MULTILINE)):
                self.npm[m[1]] = (home, re.findall(r"\"(?:main|module|import|default|types|source|require)\"\s*:\s*\"\.?/?([^\"]+)\"", f.text))
            elif q.name in ("pyproject.toml", "setup.py", "setup.cfg"):
                roots |= {home, home + "src/", home + "lib/", home + "python/"}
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
        path, _, sym = origin.partition("#")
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
            tail = path.replace(".", "/") + ".java"
            return [d for d in cs if d.path == tail or d.path.endswith("/" + tail)]
        return self._rust(ctx, path, want, cs)

    def _in(self, files: list[str], want: str, cs: list[Def], depth: int) -> list[Def]:
        hit = [d for d in cs if d.path in files and not d.owner]
        if hit:
            return hit
        for f in files:  # what a package or an index file exports again
            imports = self.x.imports.get(f, {})
            if want in imports:
                real = imports[want].partition("#")[2]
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
                found = [c for c in self.classes.get((g, name), []) if g == "Java" and c.path.endswith("/".join(segs) + ".java")]
        elif name in imports:
            if imports[name] == MANY:
                return None
            real = imports[name].partition("#")[2] or re.split(r"::|\.", imports[name])[-1]
            real = name if real in ("*", "default", "") else real
            found = [d for d in self.lookup(ctx, imports[name], real, self.classes.get((g, real), [])) if d.kind in ("class", "interface")]
        else:
            cands = self.classes.get((g, name), [])
            found = [c for c in cands if c.path == ctx] or [c for c in cands if g in ("Go", "Java") and self.folder[c.path] == self.folder[ctx]]
            if not found:
                found = [c for k, v in imports.items() if k.startswith("*") for c in (self.lookup(ctx, v.removesuffix("::*") if g == "Rust" else v, name, cands) if g in ("Rust", "Python") else [])]
        found = list({c.id: c for c in found}.values())
        if maker and found:
            made = [d for c in found for d in self.by_owner.get((g, c.name, maker), []) if self.near(c.path, d.path)]
            if not made or not all(re.search(rf"->.*\b(?:Self|{re.escape(name)})\b", d.sign) for d in made):
                return None
        return found

    def methods(self, classes: list[Def], name: str) -> list[Def]:
        g = self.lang[classes[0].path] if classes else ""
        return [d for c in classes for d in self.by_owner.get((g, c.name, name), []) if self.near(c.path, d.path)]

    def field(self, owner: str, name: str, ctx: str) -> tuple[str, str] | None:
        got = {(t, p) for t, p in self.x.fields.get((owner, name), set()) if self.lang.get(p) == self.lang[ctx] and self.near(ctx, p)}
        types = {t.partition("!")[0] for t, _ in got}
        return next(iter(got)) if len(types) == 1 and MANY not in types else None

    # ------------------------------------------------ calls

    def run(self) -> None:
        for c in self.x.calls:
            cs = self.by.get((self.lang[c.path], c.name), [])
            if not cs or c.qual == MANY and c.form == "free":
                continue
            found, sure = self._call(c, cs)
            found = list({(d.path, d.start): d for d in found}.values())
            if sure and len(found) > 1:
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
                real = imports[c.name].partition("#")[2] or re.split(r"::|\.", imports[c.name])[-1]
                real = c.name if real in ("*", "default", "") else real
                if g == "Java":
                    return [d for d in self.lookup(c.path, imports[c.name], c.name)], True
                mine = [d for d in self.by_file.get((c.path, c.name), []) if not d.owner]
                if mine:
                    return [], False  # an import and a definition with one name
                return [d for d in self.lookup(c.path, imports[c.name], real) if not d.owner], True
            me = self.x.defs[c.caller] if c.caller >= 0 else None
            found = [d for d in self.by_file.get((c.path, c.name), []) if not d.owner or (g == "Java" and me and d.owner == me.owner)]
            if len(found) > 1 and me:
                found = [d for d in found if me.start <= d.start and d.end <= me.end and d.id != me.id] or [d for d in found if not any(e.path == d.path and e.kind in ("function", "method") and e.start < d.start and d.end <= e.end for e in self._outer(d))] or found
            if not found and g == "Go":
                found = [d for d in cs if self.folder[d.path] == self.folder[c.path] and not d.owner]
            if not found:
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
        if q.startswith("self:"):
            owner, _, fld = q[5:].partition("|")
            if not fld:
                found = [d for d in self.by_owner.get((g, owner, c.name), []) if self.near(c.path, d.path)]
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
        got = self.methods(found, c.name)
        return (got, True) if got else (methods, False)  # inherited, or from a trait

    def _outer(self, d: Def) -> list[Def]:
        return self.in_path[d.path]


def _parents(p: str) -> set[str]:
    q = PurePosixPath(p)
    return {f"{q.parent}.rs", f"{q.parent}/mod.rs", f"{q.parent}/lib.rs", f"{q.parent}/main.rs"} if q.parent.name else set()
