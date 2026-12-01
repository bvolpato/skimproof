"""C, C++, C#, Kotlin, Scala, Swift, Ruby, PHP, Bash, and Zig: definitions and calls from syntax trees, in the same form as syntax.py.

Each language says in its own way what a file can name, so each has its own rule for a proof: an included header, a namespace, an import, a module, or a sourced file.
"""

from __future__ import annotations

import os
import re
from collections import Counter, defaultdict
from functools import cache, cached_property, lru_cache
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

from .binders import bound
from .repo import File

if TYPE_CHECKING:
    from .syntax import Call, Def, _Resolver

FAMILY = {"C": "C", "C++": "C", "CUDA": "C", "C#": "C#", "Kotlin": "Kotlin", "Scala": "Scala", "Swift": "Swift", "Ruby": "Ruby", "PHP": "PHP", "Shell": "Shell", "Zig": "Zig"}
PARSED = tuple(FAMILY)
OVERLOADS = {"C", "C#", "Kotlin", "Scala", "Swift", "Java"}
MANY = "?"

# name: functions, types, types whose methods another type can replace, functions without a name
_SPEC = {
    "C": ({"function_definition"}, {"class_specifier", "struct_specifier", "union_specifier", "enum_specifier"}, set(), {"lambda_expression"}),
    "C#": ({"method_declaration", "constructor_declaration", "local_function_statement"}, {"class_declaration", "interface_declaration", "struct_declaration", "record_declaration", "enum_declaration"}, {"interface_declaration"}, {"lambda_expression", "anonymous_method_expression"}),
    "Kotlin": ({"function_declaration"}, {"class_declaration", "object_declaration"}, set(), {"lambda_literal", "anonymous_function"}),
    "Scala": ({"function_definition", "function_declaration"}, {"class_definition", "object_definition", "trait_definition", "enum_definition"}, {"trait_definition"}, {"lambda_expression"}),
    "Swift": ({"function_declaration", "init_declaration", "protocol_function_declaration"}, {"class_declaration", "protocol_declaration"}, {"protocol_declaration"}, {"lambda_literal"}),
    "Ruby": ({"method", "singleton_method"}, {"class", "module"}, set(), {"block", "do_block", "lambda"}),
    "PHP": ({"function_definition", "method_declaration"}, {"class_declaration", "interface_declaration", "trait_declaration", "enum_declaration"}, {"interface_declaration"}, {"anonymous_function", "arrow_function"}),
    "Shell": ({"function_definition"}, set(), set(), set()),
    "Zig": ({"function_declaration"}, set(), set(), set()),
}
_LOOSE = re.compile(r"\b(?:virtual|override|abstract)\b|=\s*0\s*;|\bopen\s+(?:\w+\s+)*fun\b")
_ID = r"[A-Za-z_$][\w$]*"
# A name that is bound here ends here. PHP, Ruby, and shell have one scope for a function.
_BLOCKS = {
    "C": {"compound_statement", "for_statement", "for_range_loop", "if_statement", "while_statement", "switch_statement", "catch_clause", "case_statement"}, "C#": {"block", "for_statement", "foreach_statement", "if_statement", "while_statement", "using_statement", "catch_clause", "switch_section"},
    "Kotlin": {"block", "for_statement", "when_entry", "catch_block", "if_expression", "while_statement"}, "Scala": {"block", "indented_block", "case_clause", "for_expression", "if_expression"}, "Swift": {"statements", "if_statement", "guard_statement", "for_statement", "while_statement", "switch_entry", "do_statement", "catch_block"},
    "Zig": {"block", "if_statement", "for_statement", "while_statement"}, "PHP": set(), "Ruby": set(), "Shell": set(),
}
# Types without a name.
_NAMELESS = {"Kotlin": {"object_literal"}, "PHP": {"anonymous_class"}, "C": set(), "C#": set(), "Scala": set(), "Swift": set(), "Ruby": set(), "Shell": set(), "Zig": set()}


def parsers(langs: set[str]) -> dict:
    """The parsers of the languages that a repository has."""
    from importlib import import_module

    from tree_sitter import Language, Parser

    where = {"C": ("tree_sitter_c", "language"), "C++": ("tree_sitter_cpp", "language"), "CUDA": ("tree_sitter_cpp", "language"), "C#": ("tree_sitter_c_sharp", "language"), "Kotlin": ("tree_sitter_kotlin", "language"), "Scala": ("tree_sitter_scala", "language"),
             "Swift": ("tree_sitter_swift", "language"), "Ruby": ("tree_sitter_ruby", "language"), "PHP": ("tree_sitter_php", "language_php"), "Shell": ("tree_sitter_bash", "language"), "Zig": ("tree_sitter_zig", "language")}
    return {k: Parser(Language(getattr(import_module(where[k][0]), where[k][1])())) for k in langs & set(where)}


_SYSCALL = re.compile(rb"^((?:COMPAT_)?)SYSCALL_DEFINE\d\(\s{0,40}(\w{1,80}+)([^(){};]{0,2000}+)\)(?=\s{0,40}\{)", re.MULTILINE)


def _syscalls(data: bytes) -> bytes:
    """The macro with which the Linux kernel defines sys_read, as the function that it makes. The lines stay."""
    def function(m: re.Match) -> bytes:
        words = [w.strip() for w in m[3].split(b",")][1:]  # a type, a name, a type, a name
        params = b", ".join(b" ".join(words[i : i + 2]) for i in range(0, len(words), 2)) or b"void"
        return b"long " + (b"compat_" if m[1] else b"") + b"sys_" + m[2] + b"(" + params.replace(b"\n", b" ") + b")" + b"\n" * m[0].count(b"\n")

    return _SYSCALL.sub(function, data)


class Walk:
    """One file."""

    def __init__(self, x, f: File, parser, def_) -> None:
        self.x, self.f, self.parser, self.make = x, f, parser, def_
        self.g = FAMILY[f.lang]
        self.functions, self.types, self.open, self.lambdas = _SPEC[self.g]
        self.imports: dict[str, str] = {}
        self.scopes: list[dict[str, str]] = [{}]
        self.space = ""
        self.chain: list[str] = []  # the types around
        self.generic: set[str] = set()  # names of type parameters
        self.bound: Counter = Counter()  # names that the function binds, in any way
        self.given: set[str] = set()  # its parameters
        self.home: list[str] = []  # the owner of each function around
        self.foreign = False  # in a block with another this
        self.extends = False  # in an extension function, whose receiver comes before the type around it
        self.usings = 0

    def run(self) -> None:
        root = self.parser.parse(_syscalls(self.f.data) if self.g == "C" and b"SYSCALL_DEFINE" in self.f.data else self.f.data).root_node
        if any(c.type == "ERROR" and (c.end_point[0] - c.start_point[0]) * 2 > root.end_point[0] for c in root.children):
            self.x.failed.append(self.f.path)  # the grammar does not read most of it
        self.usings = len(self._all(root, "namespace_declaration", "namespace_definition")) if self.g in ("C#", "PHP") else 0
        self.x.imports[self.f.path] = self.imports
        self.lines = self.f.text.split("\n")
        self.ahead(root)
        self.walk(root, "", -1, self.f.kind == "test")

    def ahead(self, root) -> None:
        """Fields of a class can stand after the methods that use them."""
        stack = [(root, "", frozenset())]
        while stack:
            n, owner, names = stack.pop()
            names = names | self.parameters_of(n)
            self.generic = set(names)
            if n.type in self.types:
                owner = re.sub(r"<.*", "", self.text(n.child_by_field_name("name"))) or self.text(next(iter(self.kids(n, "identifier", "type_identifier")), None)) or owner
            if self.g == "C" and n.type == "field_declaration" and owner:
                for d in n.children_by_field_name("declarator"):
                    b = self._bottom(d)
                    if b is not None and b.type == "field_identifier":
                        self.field(owner, self.text(b), self.type(self.text(n.child_by_field_name("type"))))
            elif self.g == "C#" and n.type == "field_declaration" and owner:
                v = next(iter(self.kids(n, "variable_declaration")), None)
                for d in self.kids(v, "variable_declarator") if v is not None else []:
                    self.field(owner, self.text(d.child_by_field_name("name")), self.type(self.text(v.child_by_field_name("type"))))
            elif self.g in ("Kotlin", "Scala", "Swift") and owner and n.type in ("property_declaration", "val_definition", "var_definition") and n.parent is not None and n.parent.type in ("class_body", "template_body", "enum_class_body"):
                if self.g == "Scala":
                    ty = n.child_by_field_name("type")
                    if ty is not None:
                        self.field(owner, self.text(n.child_by_field_name("pattern")), self.type(self.text(ty)))
                elif self.g == "Swift":
                    ty = next(iter(self.kids(n, "type_annotation")), None)
                    if ty is not None:
                        self.field(owner, self.text(n.child_by_field_name("name")), self.type(re.sub(r"^\s*:\s*", "", self.text(ty))))
                else:
                    v = next(iter(self.kids(n, "variable_declaration")), None)
                    if v is not None and self._kotlin_type(v):
                        self.field(owner, self.text(next(iter(self.kids(v, "identifier", "simple_identifier")), None)), self._kotlin_type(v))
            if n.type not in self.functions or self.g in ("Kotlin",):
                stack += [(k, owner, names) for k in n.named_children]
        self.generic = set()

    # ------------------------------------------------ small tools

    def parameters_of(self, n) -> frozenset[str]:
        """The names of the type parameters that this node brings: class Box<T>, template <typename T>."""
        kids = [k for k in n.named_children if k.type in ("type_parameters", "type_parameter_list", "template_parameter_list")] if n.type in self.types or n.type in self.functions or n.type == "template_declaration" else []
        return frozenset(w for k in kids for w in re.findall(r"[A-Za-z_]\w*", self.text(k)) if w not in ("class", "typename", "in", "out", "reified", "each"))

    def text(self, n) -> str:
        return n.text.decode("utf-8", "replace") if n is not None else ""

    def kids(self, n, *types: str) -> list:
        return [c for c in n.named_children if c.type in types]

    def type(self, t: str) -> str:
        """A type with its path, and without references, pointers, wrappers, and arguments."""
        t = re.sub(r"\b(?:const|volatile|static|struct|class|enum|union|constexpr|inline|mutable|typename|readonly|unowned|weak)\b", " ", t)
        t = re.sub(r"\s+", " ", t).strip(" &*?!\\:")
        through = ""
        for _ in range(3):
            m = re.match(r"(?:[\w:.]+::)?(?:unique_ptr|shared_ptr|weak_ptr|optional|atomic|reference_wrapper|not_null)\s*<(.*)>$", t) if self.g == "C" else None
            if not m:
                break
            t, through = m[1].strip(" &*?!"), "^"  # value->f() is of the type, and value.f() is of the wrapper
        t = re.split(r"[<\[(]", t)[0].strip(" &*?!")
        if t in self.generic:
            return ""
        return through + t if re.fullmatch(rf"\\?{_ID}(?:(?:::|\.|\\){_ID})*", t) else ""

    def bind(self, name: str, made: str) -> None:
        s = self.scopes[-1]
        if not re.fullmatch(rf"[@$]?{_ID}", name) or (len(self.scopes) == 1 and not made and name not in s):
            return
        s[name] = made if name not in s or s[name] == made else ""

    def field(self, owner: str, name: str, made: str) -> None:
        if owner and name:
            self.x.fields[owner, name].add((made or MANY, self.f.path))

    def define(self, n, name: str, owner: str, kind: str, test: bool, arity: tuple[int, int] = (-1, -1)) -> int:
        i = self.make(n, name, owner, kind, test, self.f.path, self.lines)
        d = self.x.defs[i]
        d.space, d.lo, d.hi = self.space, *arity
        d.outer = ".".join(self.chain)
        return i

    def call(self, fn: int, test: bool, at, name: str, qual: str, form: str, n: int = -1, dot: bool = False) -> None:
        if not test and re.fullmatch(rf"{_ID}[?!]?", name):
            c = self.x.add_call(fn, self.f.path, at.start_point[0] + 1, name, qual, form)
            c.n, c.space, c.outer, c.dot = n, self.space, ".".join(self.chain), dot
            if self.foreign and (form == "free" or qual.startswith(("self:", "field:"))):
                c.qual = MANY

    def local(self, name: str) -> str:
        """The mark of a name that a variable of the function can hide."""
        return MANY if self.bound[name] or any(name in s for s in self.scopes[1:]) else ""

    def inside(self, node, scope: dict[str, str], owner: str, fn: int, test: bool) -> None:
        self.scopes.append(scope)
        self.walk(node, owner, fn, test)
        self.scopes.pop()

    def receiver(self, q: str, owner: str) -> str:
        me = ("self",) if self.g in ("Swift", "Ruby") else ("this",)
        q = re.sub(r"\s+|[?!]+(?=\.|$)|^\((.*)\)$", lambda m: m[1] or "" if m.lastindex else "", q).replace("->", ".").replace("?.", ".")
        if q in me:
            return f"self:{owner}" if owner else MANY
        if q in ("super", "base") and self.g in ("C#", "Kotlin", "Scala", "Swift"):
            return f"super:{owner}" if owner and (q == "base") == (self.g == "C#") else MANY
        head, _, rest = q.partition(".")
        if head in me and re.fullmatch(_ID, rest):
            return f"self:{owner}|{rest}" if owner else MANY
        if re.fullmatch(rf"[@$]?{_ID}", head) and (not rest or re.fullmatch(_ID, rest)):
            for s in reversed(self.scopes):
                if head in s:
                    # A second binding can be in an inner block, or of another type.
                    sure = s[head] and self.bound[head] + (head in self.given) <= 1
                    return f"@{s[head]}" + (f"|{rest}" if rest else "") if sure else MANY
            if self.bound[head]:
                return MANY
            if not rest and owner and self.g in ("C", "C#", "Kotlin", "Scala", "Swift") and not self.extends:
                return f"field:{owner}|{head}"  # perhaps a field without this: another file can say so
        return q if re.fullmatch(rf"\\?{_ID}(?:(?:\.|::|\\){_ID})*", q) else MANY

    # ------------------------------------------------ the walk

    def walk(self, n, owner: str, fn: int, test: bool) -> None:
        for c in n.named_children:
            self.node(c, owner, fn, test)

    def node(self, c, owner: str, fn: int, test: bool) -> None:
        more = self.parameters_of(c) - self.generic
        if more:
            self.generic |= more
            self._node(c, owner, fn, test)
            self.generic -= more
        else:
            self._node(c, owner, fn, test)

    def _node(self, c, owner: str, fn: int, test: bool) -> None:
        t = c.type
        if t in self.functions:
            self.function(c, owner, fn, test)
            return
        if t in self.types and self.typed(c, owner, fn, test):
            return
        if t in _NAMELESS[self.g] or (t == "instance_expression" and any(k.type == "template_body" for k in c.named_children)):
            # A type without a name has its own this.
            if t == "instance_expression":
                self.n_scala(c, owner, fn, test)
            name = f"(nameless {c.start_point[0] + 1}:{c.start_point[1]})"
            self.chain.append(name)
            self.walk(c, name, fn, test)
            self.chain.pop()
            return
        if t in self.lambdas:
            before, self.foreign = self.foreign, self.foreign or self._other_this(c)
            self.inside(c, {k: v for k, v in self.params(c).items()}, owner, fn, test)
            self.foreign = before
            return
        if t in _BLOCKS[self.g] and self.home:  # a name of a block ends with it
            self.scopes.append({})
            if not getattr(self, "n_" + {"C#": "cs"}.get(self.g, self.g.lower()))(c, owner, fn, test):
                self.walk(c, owner, fn, test)
            self.scopes.pop()
            return
        if getattr(self, "n_" + {"C#": "cs"}.get(self.g, self.g.lower()))(c, owner, fn, test):
            return
        self.walk(c, owner, fn, test)

    def _other_this(self, c) -> bool:
        """A block that another object runs as its own: o.apply { save() }."""
        n = c.parent
        for _ in range(3):
            if n is None or n.type in ("call_expression", "call"):
                break
            n = n.parent
        head = re.split(r"[({\s]", self.text(n)[:400], maxsplit=1)[0] if n is not None and n.type in ("call_expression", "call") else ""
        head = self.text(n)[: max(0, c.start_byte - n.start_byte)][-80:] if head else ""
        names = {"Kotlin": r"\b(?:apply|with|run|buildString|buildList|buildMap|buildSet)\b", "Ruby": r"\b(?:(?:instance|class|module)_(?:eval|exec)|define_method|Class\.new|Struct\.new|Module\.new)\b"}.get(self.g)
        return bool(names and re.search(names + r"[^\n]*$", head))

    def typed(self, c, owner: str, fn: int, test: bool) -> bool:
        name = self.text(c.child_by_field_name("name"))
        if not name and self.g == "Kotlin":
            name = self.text(next(iter(self.kids(c, "identifier", "type_identifier")), None))
        if self.g == "C" and (c.child_by_field_name("body") is None or not name):
            if not name and c.parent is not None and c.parent.type == "type_definition":
                name = self.text(c.parent.child_by_field_name("declarator"))
            if c.child_by_field_name("body") is None or not re.fullmatch(_ID, name):
                return False
        name = re.sub(r"<.*", "", name)
        head = self.text(c)[:240].split("{")[0]
        loose = c.type in self.open or re.search(r"\b(?:abstract|sealed|interface|trait)\b", head) is not None and self.g in ("Kotlin", "C#", "PHP", "Scala")
        short = re.split(r"::|\\|\.", name)[-1]
        extension = self.g == "Swift" and any(k.type == "extension" for k in c.children)
        self.x.bases[self.f.path, short] += self.bases(c)
        if not extension:
            self.define(c, short, "", "interface" if loose else "class", test)
        if self.g == "Kotlin":
            for p in (q for k in self.kids(c, "primary_constructor") for q in self._all(k, "class_parameter")):
                nm = self.text(next(iter(self.kids(p, "identifier", "simple_identifier")), None))
                self.field(short, nm, self._kotlin_type(p))
        if self.g == "Scala":
            for p in (q for k in self.kids(c, "class_parameters") for q in self.kids(k, "class_parameter")):
                self.field(short, self.text(p.child_by_field_name("name")), self.type(self.text(p.child_by_field_name("type"))))
        before, chain = self.space, self.chain
        segs = [x for x in re.split(r"::|\\|\.", name) if x]
        if self.g == "Ruby" and c.type == "module":
            self.space = "::".join(x for x in (before, *chain, name) if x)
            self.chain = []
        else:
            self.chain = segs if extension else [*chain, *segs]
        self.walk(c, short, fn, test)
        self.space, self.chain = before, chain
        return True

    def bases(self, c) -> list[str]:
        """What a type extends, in order. Interfaces are in it for the languages that do not tell them apart."""
        rows: list = []
        first: list = []
        for k in c.named_children:
            if k.type in ("base_class_clause", "base_list", "extends_clause", "base_clause"):
                rows += [x for x in k.named_children if x.type in ("type_identifier", "qualified_identifier", "template_type", "identifier", "qualified_name", "generic_name", "generic_type", "stable_type_identifier", "name")]
            elif k.type == "inheritance_specifier":
                rows += k.named_children[:1]
            elif k.type == "delegation_specifiers":
                rows += [u for s in k.named_children for u in ([s.named_children[0]] if s.named_children and s.named_children[0].type == "user_type" else self._all(s, "user_type")[:1])]
            elif k.type == "superclass":
                rows += k.named_children[:1]
            elif k.type in ("declaration_list", "body_statement"):
                first += [x for u in self.kids(k, "use_declaration") for x in u.named_children if x.type in ("name", "qualified_name")]
                for u in self.kids(k, "call"):
                    if self.text(u.child_by_field_name("method")) in ("include", "prepend") and u.child_by_field_name("arguments") is not None:
                        first[:0] = u.child_by_field_name("arguments").named_children  # the last one is first
                        if self.text(u.child_by_field_name("method")) == "prepend":
                            self.x.loose.add((self.text(c.child_by_field_name("name")).split("::")[-1], "*"))  # it is before the type itself
        return [self.type(self.text(r)) or MANY for r in [*first, *rows]]

    def function(self, c, owner: str, fn: int, test: bool) -> None:
        name, mine, body = self.named(c, owner)
        if not name:
            self.walk(c, owner, fn, test)
            return
        if self.g == "C" and name in ("TEST", "TEST_F", "TEST_P", "TYPED_TEST", "BENCHMARK_F", "TEST_CASE"):
            test = True
        if self.home and mine and mine == self.home[-1] and self.g not in ("C", "Ruby", "PHP"):
            mine = ""  # a function in a function
        params, arity = self.params(c), self.arity(c)
        kind = "method" if mine else "function"
        whole = self.text(c)
        at = re.search(rf"\b{re.escape(name)}\s*[<(]", whole)
        head = whole[: at.start()] if at and self.g != "C" else whole[: (body.start_byte - c.start_byte) if body is not None else 400]
        made = self.define(c, name, mine, kind, test, arity)
        d = self.x.defs[made]
        d.loose = bool(self.g != "Shell" and _LOOSE.search(head) or body is None and self.g in ("Kotlin", "Scala", "C#", "PHP") and mine)
        d.static = bool(self.g == "C" and re.search(r"(?:^|\s)static\b", head)) and not mine
        d.on_class = self.g == "Ruby" and (c.type == "singleton_method" or any(p.type == "singleton_class" for p in self._up(c)))
        if self.g == "C":
            d.key = self.key(c)
            segs = [s for s in re.sub(r"<[^<>]*(?:<[^<>]*>[^<>]*)*>", "", self.text(self._fdecl(c).child_by_field_name("declarator")) if self._fdecl(c) is not None else "").replace(" ", "").split("::") if s]
            if len(segs) > 1:
                d.space = "::".join(x for x in (self.space, *segs[:-2]) if x)
                d.outer = ".".join(x for x in (*self.chain, segs[-2]) if x)
        outside = not self.home
        if outside:
            part = whole[(body.start_byte - c.start_byte) :] if body is not None else ""
            self.bound, self.given = bound(self.g, part), set(params)
        self.home.append(mine or owner)
        self.scopes.append(params)
        extends, self.extends = self.extends, self.extends or (self.g == "Kotlin" and bool(owner) and mine not in ("", owner))
        if body is None:
            self.walk(c, mine or owner, made, test)
        elif self.g in ("Scala", "Zig"):
            self.node(body, mine or owner, made, test)  # the body can be one expression
        else:
            self.walk(body, mine or owner, made, test)
        self.extends = extends
        self.scopes.pop()
        self.home.pop()
        if outside:
            self.bound, self.given = Counter(), set()

    def _up(self, c) -> list:
        out = []
        while c.parent is not None and c.parent.type not in self.types:
            c = c.parent
            out.append(c)
        return out

    def _fdecl(self, c):
        d = c.child_by_field_name("declarator")
        while d is not None and d.type != "function_declarator":
            d = d.child_by_field_name("declarator") or (d.named_children[-1] if d.named_children else None)
        return d

    def key(self, c) -> str:
        """The types of the parameters, in a form that a header and a source file share."""
        fd = self._fdecl(c) if c.type != "function_declarator" else c
        ps = fd.child_by_field_name("parameters") if fd is not None else None
        out = []
        for p in ps.named_children if ps is not None else []:
            if p.type != "comment" and self.text(p) != "void":
                t = re.sub(r"\b(?:const|volatile|struct|class|enum|typename|unsigned|signed)\b", " ", self.text(p.child_by_field_name("type")))
                out.append((re.sub(r"<.*", "<>", t.strip(), flags=re.DOTALL).split("::")[-1].strip() or "int") if p.type != "variadic_parameter" else "...")
        return ",".join(out)

    def named(self, c, owner: str) -> tuple[str, str, object]:
        body = c.child_by_field_name("body") or next(iter(self.kids(c, "function_body", "block", "compound_statement")), None)
        if self.g == "C":
            d = c.child_by_field_name("declarator")
            while d is not None and d.type in ("pointer_declarator", "reference_declarator", "parenthesized_declarator", "attributed_declarator"):
                d = d.child_by_field_name("declarator") or (d.named_children[-1] if d.named_children else None)
            d = d.child_by_field_name("declarator") if d is not None and d.type == "function_declarator" else None
            full = re.sub(r"<[^<>]*(?:<[^<>]*>[^<>]*)*>", "", self.text(d)).replace(" ", "")
            segs = [s for s in full.split("::") if s]
            if not segs or not re.fullmatch(rf"~?{_ID}", segs[-1]):
                return "", "", body
            return segs[-1].lstrip("~"), (segs[-2] if len(segs) > 1 else owner), body
        name = self.text(c.child_by_field_name("name"))
        if self.g == "Kotlin":
            name = name or self.text(next(iter(self.kids(c, "identifier", "simple_identifier")), None))
            m = re.match(rf"(?:[\w@()\"., ]+\s+)?fun\s+(?:<[^>]*>\s*)?(?:({_ID})(?:<[^>]*>)?\??\.)({_ID})", self.text(c)[:300])
            return name, (m[1] if m else owner), body  # an extension function belongs to its receiver
        if self.g == "Swift" and c.type == "init_declaration":
            name = "init"
        if self.g == "C#" and c.type == "local_function_statement":
            return name, "", body
        if self.g == "Zig":
            return name, owner, body
        return name, "" if self.g == "Shell" else owner, body

    # ------------------------------------------------ parameters

    def _all(self, n, *types: str) -> list:
        out, stack = [], list(n.named_children)
        while stack:
            c = stack.pop(0)
            if c.type in types:
                out.append(c)
            else:
                stack += c.named_children
        return out

    def _plist(self, c):
        if c.type in ("function_declarator", "abstract_function_declarator"):
            return c.child_by_field_name("parameters")
        if self.g == "C":
            fd = next(iter(self._all(c.child_by_field_name("declarator") or c, "function_declarator", "abstract_function_declarator") if (c.child_by_field_name("declarator") or c).type not in ("function_declarator", "abstract_function_declarator") else [c.child_by_field_name("declarator") or c]), None)
            return fd.child_by_field_name("parameters") if fd is not None else None
        return c.child_by_field_name("parameters") or next(iter(self.kids(c, "function_value_parameters", "parameters", "lambda_parameters", "parameter_list", "block_parameters")), None)

    def _kotlin_type(self, p) -> str:
        return self.type(self.text(next(iter(self.kids(p, "user_type", "nullable_type")), None)))

    def params(self, c) -> dict[str, str]:
        out: dict[str, str] = {}
        ps = self._plist(c)
        if self.g == "Swift":
            for p in self.kids(c, "parameter"):
                names = [x for x in p.children_by_field_name("name") if x.type == "simple_identifier"]
                types = [x for x in p.named_children if x.type in ("user_type", "optional_type")]
                if names:
                    out[self.text(names[-1])] = self.type(self.text(types[0])) if types else ""
            return out
        if ps is None:
            return out
        for p in ps.named_children:
            if self.g == "C":
                d = p.child_by_field_name("declarator")
                text = self.text(d)
                if m := re.search(rf"\(\s*[*&^]\s*(?:const\s+)?({_ID})", text):  # a pointer to a function, or to an array
                    out[m[1]] = ""
                for nm in re.findall(rf"({_ID})\s*(?:\[[^\]]*\])?\s*(?:=.*)?$", text):
                    out[nm] = self.type(self.text(p.child_by_field_name("type"))) if "(" not in text else ""
            elif self.g == "Kotlin":
                nm = self.text(next(iter(self.kids(p, "identifier", "simple_identifier")), None))
                out[nm] = self._kotlin_type(p)
            elif self.g == "PHP":
                nm = self.text(p.child_by_field_name("name"))
                out[nm] = self.type(self.text(p.child_by_field_name("type")))
                if p.type == "property_promotion_parameter":
                    self.x.fields[self._owner_of(c), nm.lstrip("$")].add((out[nm] or MANY, self.f.path))
            elif self.g == "Ruby":
                for nm in re.findall(_ID, self.text(p.child_by_field_name("name") or p))[:1]:
                    out[nm] = ""
            else:
                nm = self.text(p.child_by_field_name("name"))
                if nm:
                    out[nm] = self.type(self.text(p.child_by_field_name("type")))
        return {k: v for k, v in out.items() if k}

    def _owner_of(self, c) -> str:
        n = c.parent
        while n is not None and n.type not in self.types:
            n = n.parent
        return self.text(n.child_by_field_name("name")) if n is not None else ""

    def arity(self, c) -> tuple[int, int]:
        ps = self.kids(c, "parameter") if self.g == "Swift" else list(self._plist(c).named_children) if self._plist(c) is not None else []
        if self.g == "Kotlin":
            ps = [p for p in ps if p.type == "parameter"]
        ps = [p for p in ps if p.type not in ("comment", "line_comment") and self.text(p) != "void"]
        raw = self.text(self._plist(c)) if self._plist(c) is not None else ""
        many = any(p.type in ("variadic_parameter", "variadic_parameter_declaration", "splat_parameter", "optional_parameter_declaration_pack") or re.search(r"\.\.\.|\bvararg\b|\bparams\b|\*$", self.text(p)) for p in ps) or "..." in raw
        optional = sum(p.type in ("optional_parameter", "optional_parameter_declaration") or re.search(r"[^=!<>]=[^=]", self.text(p)) is not None for p in ps)
        if self.g == "Kotlin":
            optional = len(re.findall(r"[^=!<>]=[^=>]", raw))
        if self.g == "Swift":
            optional = len(c.children_by_field_name("default_value"))
        if self.g == "C#" and re.search(r"\bparams\b", raw) and not many:  # the last one is not a node of its own
            return (max(0, len(ps) - optional), 99)
        return (max(0, len(ps) - optional - many), 99 if many else len(ps))

    def count(self, c) -> int:
        if c.parent is not None and c.parent.type == "call_expression" and self.g in ("Kotlin", "Swift", "Scala") and c.parent.named_children and c.parent.named_children[0] == c:
            return -1  # more arguments follow: f(1) { ... }, or f(1)(2)
        a = c.child_by_field_name("arguments") or next(iter(self.kids(c, "value_arguments", "arguments", "argument_list", "call_suffix")), None)
        if a is not None and a.type == "call_suffix":
            if self.kids(a, "lambda_literal"):
                return -1
            a = next(iter(self.kids(a, "value_arguments")), None)
        if a is None:
            return -1
        if any(x.type in ("lambda_literal", "annotated_lambda", "spread_element", "parameter_pack_expansion") for x in [*a.named_children, *c.named_children]):
            return -1
        return len([x for x in a.named_children if x.type != "comment"])

    # ------------------------------------------------ one language each. True if the children are done.

    def n_c(self, c, owner: str, fn: int, test: bool) -> bool:
        t = c.type
        if t == "preproc_include":
            raw = self.text(c.child_by_field_name("path"))
            p = raw.strip('"<>')
            self.imports[f"#{p}"] = ("<" if raw.startswith("<") else "") + p
            return True
        if t == "namespace_alias_definition":
            self.x.alias[self.f.path][self.text(c.child_by_field_name("name"))] = self.text(c.named_children[-1])
            return True
        if t == "alias_declaration":
            self.x.alias[self.f.path][self.text(c.child_by_field_name("name"))] = self.type(self.text(c.child_by_field_name("type"))) or MANY
            return True
        if t == "using_declaration":
            s = re.sub(r"^\s*using\s+|[;\s]+$", "", self.text(c))
            if s.startswith("namespace "):
                self.imports["*" + s[10:].strip()] = s[10:].strip()
            elif "::" in s:
                self.x.alias[self.f.path][s.split("::")[-1]] = s
            return True
        if t == "type_definition" and c.child_by_field_name("type") is not None and c.child_by_field_name("type").child_by_field_name("body") is None:
            nm = self.text(c.child_by_field_name("declarator"))
            if re.fullmatch(_ID, nm) and nm != self.type(self.text(c.child_by_field_name("type"))):
                self.x.alias[self.f.path][nm] = self.type(self.text(c.child_by_field_name("type"))) or MANY
            return True
        if t == "namespace_definition":
            before = self.space
            self.space = "::".join(x for x in (before, self.text(c.child_by_field_name("name"))) if x)
            self.walk(c, owner, fn, test)
            self.space = before
            return True
        if t in ("preproc_function_def", "preproc_def"):
            i = self.define(c, self.text(c.child_by_field_name("name")), "", "macro" if t == "preproc_function_def" else "const", test)
            self.x.defs[i].space = self.x.defs[i].outer = ""  # a macro is in no namespace
            return True
        if t in ("declaration", "field_declaration"):
            ds = c.children_by_field_name("declarator")
            fns = [d for d in ds for d in [self._bottom(d)] if d is not None and d.type == "function_declarator"]
            if fns and fn < 0:
                for d in fns:
                    if m := re.match(rf"\(\s*[*&^]\s*({_ID})", self.text(d)):  # a pointer to a function
                        self.field(owner, m[1], "")
                        continue
                    nm = re.sub(r"<.*>", "", self.text(d.child_by_field_name("declarator"))).split("::")[-1]
                    self.x.declared[self.f.path].add((owner, nm))
                    self.x.protos[owner, nm].append((self.f.path, self.space, *self.arity(d), self.key(d)))
                    if owner and _LOOSE.search(self.text(c)):
                        self.x.loose.add((owner, nm))
                return True
            made = self.type(self.text(c.child_by_field_name("type")))
            for d in ds:
                v = d.child_by_field_name("value") if d.type == "init_declarator" else None
                if v is not None:
                    self.node(v, owner, fn, test)
                b = self._bottom(d)
                nm = self.text(b)
                got = made if made and made != "auto" else self._made_c(v)
                if t == "field_declaration":
                    self.field(owner, nm, got)
                elif fn >= 0 or not fns:
                    self.bind(nm, got)
            for k in c.named_children:
                if k.type in self.types:
                    self.node(k, owner, fn, test)
            return True
        if t == "for_range_loop":
            self.bind(self.text(self._bottom(c.child_by_field_name("declarator"))), self.type(self.text(c.child_by_field_name("type"))) if self.text(c.child_by_field_name("type")) != "auto" else "")
        if t == "call_expression":
            g = c.child_by_field_name("function")
            if g is not None and g.type == "template_function":
                g = g.child_by_field_name("name")
            if g is not None and g.type == "identifier":
                self.call(fn, test, g, self.text(g), self.local(self.text(g)), "free", self.count(c))
            elif g is not None and g.type == "field_expression":
                f = g.child_by_field_name("field")
                nm = self.text(f.child_by_field_name("name")) if f is not None and f.type == "template_method" else self.text(f)
                dot = "->" not in self.text(g)[len(self.text(g.child_by_field_name("argument"))) :]
                self.call(fn, test, f or g, nm, self.receiver(self.text(g.child_by_field_name("argument")), owner), "method", self.count(c), dot)
            elif g is not None and g.type == "qualified_identifier":
                segs = [s for s in re.sub(r"<[^<>]*(?:<[^<>]*>[^<>]*)*>", "", self.text(g)).replace(" ", "").split("::") if s]
                if len(segs) > 1:
                    self.call(fn, test, g, segs[-1], "::".join(segs[:-1]), "path", self.count(c))
        elif t == "new_expression":
            made = self.type(self.text(c.child_by_field_name("type")))
            if made:
                self.call(fn, test, c, made.split("::")[-1], made, "new")
        return False

    def _bottom(self, d):
        while d is not None and d.type in ("init_declarator", "pointer_declarator", "reference_declarator", "array_declarator", "attributed_declarator"):
            d = d.child_by_field_name("declarator") or (d.named_children[-1] if d.named_children else None)
        return d

    def _made_c(self, v) -> str:
        if v is None:
            return ""
        s = self.text(v)
        if v.type == "new_expression":
            return self.type(self.text(v.child_by_field_name("type")))
        if m := re.match(r"(?:std::)?make_(?:unique|shared)\s*<\s*([\w:]+)\s*>\s*\(", s):
            return "^" + self.type(m[1]) if self.type(m[1]) else ""
        if (v.type in ("compound_literal_expression",) or re.match(r"[A-Z]\w*(?:::[A-Z]\w*)*\s*[({]", s)) and (m := re.match(r"([\w:]+)", s)):
            return self.type(m[1])
        return ""

    def n_cs(self, c, owner: str, fn: int, test: bool) -> bool:
        t = c.type
        if t in ("namespace_declaration", "file_scoped_namespace_declaration"):
            before = self.space
            self.space = ".".join(x for x in (before, self.text(c.child_by_field_name("name"))) if x)
            self.walk(c, owner, fn, test)
            if t == "namespace_declaration":
                self.space = before
            return True
        if t == "using_directive":
            s = re.sub(r"^\s*(?:global\s+)?using\s+|;\s*$", "", self.text(c)).strip()
            if self.usings > 1 and c.parent is not None and c.parent.type == "declaration_list":
                return True  # it is only for one of several namespaces of the file
            if m := re.match(r"(\w+)\s*=\s*([\w.]+)$", s):
                self.imports[m[1]] = m[2]
            elif not s.startswith("static "):
                self.imports["*" + s] = s
            return True
        if t in ("field_declaration", "local_declaration_statement"):
            v = next(iter(self.kids(c, "variable_declaration")), None)
            for d in self.kids(v, "variable_declarator") if v is not None else []:
                for k in d.named_children[1:]:
                    self.node(k, owner, fn, test)
                ty = self.text(v.child_by_field_name("type"))
                value = next((k for k in d.named_children[1:]), None)
                value = value.named_children[0] if value is not None and value.type == "equals_value_clause" and value.named_children else value
                made = self.type(ty) if ty != "var" else self.type(self.text(value.child_by_field_name("type"))) if value is not None and value.type == "object_creation_expression" else ""
                nm = self.text(d.child_by_field_name("name"))
                self.field(owner, nm, made) if t == "field_declaration" else self.bind(nm, made)
            return True
        if t == "property_declaration":
            self.field(owner, self.text(c.child_by_field_name("name")), self.type(self.text(c.child_by_field_name("type"))))
        if t == "foreach_statement":
            self.bind(self.text(c.child_by_field_name("left")), self.type(self.text(c.child_by_field_name("type"))) if self.text(c.child_by_field_name("type")) != "var" else "")
        if t == "invocation_expression":
            g = c.child_by_field_name("function")
            if g is not None and g.type == "member_access_expression":
                nm = g.child_by_field_name("name")
                before = self.text(g)[: nm.start_byte - g.start_byte].rstrip(". ?!\n\t")
                self.call(fn, test, nm, re.sub(r"<.*", "", self.text(nm)), self.receiver(before, owner), "method", self.count(c))
            elif g is not None and g.type in ("identifier", "generic_name"):
                nm = re.sub(r"<.*", "", self.text(g))
                self.call(fn, test, g, nm, self.local(nm), "free", self.count(c))
        elif t == "object_creation_expression":
            made = self.type(self.text(c.child_by_field_name("type")))
            if made:
                self.call(fn, test, c, made.split(".")[-1], made, "new")
        return False

    def n_kotlin(self, c, owner: str, fn: int, test: bool) -> bool:
        t = c.type
        if t == "package_header":
            self.space = re.sub(r"^\s*package\s+", "", self.text(c)).strip(" ;")
            return True
        if t == "import":
            s = re.sub(r"^\s*import\s+", "", self.text(c)).strip(" ;")
            full, _, alias = s.partition(" as ")
            if full.endswith(".*"):
                self.imports["*" + full[:-2]] = full[:-2]
            else:
                self.imports[alias.strip() or full.split(".")[-1]] = full.strip()
            return True
        if t == "companion_object":
            self.walk(c, owner, fn, test)
            return True
        if t == "property_declaration":
            v = next(iter(self.kids(c, "variable_declaration")), None)
            value = next((k for k in c.named_children if k.type not in ("variable_declaration", "modifiers", "getter", "setter", "type_parameters", "user_type")), None)
            for k in c.named_children:
                if k.type != "variable_declaration":
                    self.node(k, owner, fn, test)
            if v is not None:
                nm = self.text(next(iter(self.kids(v, "identifier", "simple_identifier")), None))
                made = self._kotlin_type(v) or self._made_upper(value)
                self.field(owner, nm, made) if owner and fn < 0 else self.bind(nm, made)
            return True
        if t == "call_expression" and c.named_children:
            g = c.named_children[0]
            if g.type in ("identifier", "simple_identifier"):
                nm = self.text(g)
                self.call(fn, test, g, nm, self.local(nm), "free", self.count(c))
            elif g.type == "navigation_expression" and g.named_children:
                last = g.named_children[-1]
                last = last.named_children[-1] if last.type == "navigation_suffix" and last.named_children else last
                before = self.text(g)[: last.start_byte - g.start_byte].rstrip(". ?!\n\t")
                self.call(fn, test, last, self.text(last), self.receiver(before, owner), "method", self.count(c))
        return False

    def _made_upper(self, v) -> str:
        """Store(1) makes a Store, where a call of a type makes a value of it."""
        return m[1] if v is not None and v.type == "call_expression" and (m := re.match(r"((?:\w+\.)*[A-Z]\w*)\s*(?:<[^>]*>)?\s*\(", self.text(v))) else ""

    def n_scala(self, c, owner: str, fn: int, test: bool) -> bool:
        t = c.type
        if t == "package_clause":
            self.space = ".".join(x for x in (self.space, re.sub(r"\s+", "", self.text(c.child_by_field_name("name")))) if x)
            if c.child_by_field_name("body") is not None:
                self.walk(c, owner, fn, test)
            return True
        if t == "import_declaration":
            s = re.sub(r"^\s*import\s+", "", self.text(c)).strip()
            m = re.match(r"([\w.]+?)\.(?:\{(.*)\}|(_|\*)|(\w+))$", s, re.DOTALL)
            if m and m[3]:
                self.imports["*" + m[1]] = m[1]
            elif m and m[4]:
                self.imports[m[4]] = f"{m[1]}.{m[4]}"
            elif m:
                for part in m[2].split(","):
                    a, _, b = (x.strip() for x in re.sub(r"\s+as\s+|\s*=>\s*", "\0", part.strip()).partition("\0"))
                    if a in ("_", "*"):
                        self.imports["*" + m[1]] = m[1]
                    elif a:
                        self.imports[b or a] = f"{m[1]}.{a}"
            return True
        if t in ("val_definition", "var_definition", "val_declaration", "var_declaration"):
            v, ty = c.child_by_field_name("value"), c.child_by_field_name("type")
            if v is not None:
                self.node(v, owner, fn, test)
            nm = self.text(c.child_by_field_name("pattern") or c.child_by_field_name("name"))
            made = self.type(self.text(ty)) if ty is not None else self.type(re.sub(r"^\s*new\s+", "", self.text(v))) if v is not None and v.type == "instance_expression" else self._made_upper(v)
            self.field(owner, nm, made) if owner and fn < 0 else self.bind(nm, made)
            return True
        if t == "call_expression":
            g = c.child_by_field_name("function")
            g = g.child_by_field_name("function") if g is not None and g.type == "generic_function" else g
            if g is not None and g.type == "identifier":
                nm = self.text(g)
                self.call(fn, test, g, nm, self.local(nm), "free", self.count(c))
            elif g is not None and g.type == "field_expression":
                f = g.child_by_field_name("field")
                self.call(fn, test, f, self.text(f), self.receiver(self.text(g.child_by_field_name("value")), owner), "method", self.count(c))
        elif t == "instance_expression":
            made = self.type(re.sub(r"^\s*new\s+", "", self.text(c)))
            if made:
                self.call(fn, test, c, made.split(".")[-1], made, "new")
        return False

    def n_swift(self, c, owner: str, fn: int, test: bool) -> bool:
        t = c.type
        if t == "import_declaration":
            for m in re.findall(r"import\s+(?:\w+\s+)?(\w+)", self.text(c)):
                self.imports["*" + m] = m
            return True
        if t == "property_declaration":
            ty = next(iter(self.kids(c, "type_annotation")), None)
            v = c.child_by_field_name("value")
            if v is not None:
                self.node(v, owner, fn, test)
            for k in self.kids(c, "computed_property"):
                self.walk(k, owner, fn, test)
            nm = self.text(c.child_by_field_name("name"))
            made = self.type(re.sub(r"^\s*:\s*", "", self.text(ty))) if ty is not None else self._made_upper(v)
            self.field(owner, nm, made) if owner and fn < 0 else self.bind(nm, made)
            return True
        if t == "call_expression" and c.named_children:
            g = c.named_children[0]
            if g.type == "simple_identifier":
                nm = self.text(g)
                self.call(fn, test, g, nm, self.local(nm), "free", self.count(c))
            elif g.type == "navigation_expression":
                s = g.child_by_field_name("suffix")
                last = s.named_children[-1] if s is not None and s.named_children else None
                if last is not None:
                    self.call(fn, test, last, self.text(last), self.receiver(self.text(g.child_by_field_name("target")), owner), "method", self.count(c))
        return False

    def n_ruby(self, c, owner: str, fn: int, test: bool) -> bool:
        t = c.type
        if t == "assignment":
            left, right = c.child_by_field_name("left"), c.child_by_field_name("right")
            if right is not None:
                self.node(right, owner, fn, test)
            m = re.match(r"((?:::)?(?:[A-Z]\w*::)*[A-Z]\w*)\.new\b", self.text(right))
            made = m[1].lstrip(":") if m else ""
            nm = self.text(left)
            if left is not None and left.type == "instance_variable":
                self.field(owner, nm, made)
            elif left is not None and left.type == "identifier":
                self.bind(nm, made)
                if nm not in self.scopes[-1]:
                    self.scopes[-1][nm] = made
            return True
        if t == "singleton_class":
            self.walk(c, owner, fn, test)
            return True
        if t == "call":
            r, m = c.child_by_field_name("receiver"), c.child_by_field_name("method")
            nm = self.text(m)
            if r is None and nm in ("require_relative", "require", "load"):
                s = re.search(r"[\"']([^\"']+)[\"']", self.text(c))
                if s:
                    self.imports[f"#{s[1]}"] = ("./" if nm == "require_relative" else "") + s[1]
                return True
            if r is None:
                self.call(fn, test, m or c, nm, self.local(nm), "free", self.count(c))
            elif nm == "new" and r.type in ("constant", "scope_resolution"):
                self.call(fn, test, r, self.text(r).split("::")[-1], self.text(r).lstrip(":"), "new")
            else:
                q = self.text(r)
                self.call(fn, test, m, nm, f"self:{owner}|{q}" if r.type == "instance_variable" and owner else self.receiver(q, owner), "method", self.count(c))
        return False

    def n_php(self, c, owner: str, fn: int, test: bool) -> bool:
        t = c.type
        if t == "namespace_definition":
            before = self.space
            self.space = self.text(c.child_by_field_name("name"))
            self.walk(c, owner, fn, test)
            if c.child_by_field_name("body") is not None:
                self.space = before
            return True
        if t == "namespace_use_declaration":
            s = re.sub(r"^\s*use\s+(?:function\s+|const\s+)?|;\s*$", "", self.text(c)).strip()
            m = re.match(r"([\w\\]+)\\\{(.*)\}$", s, re.DOTALL)
            for part in ([f"{m[1]}\\{x.strip()}" for x in m[2].split(",")] if m else s.split(",")):
                full, _, alias = (x.strip() for x in part.strip().partition(" as "))
                if full:
                    self.imports[alias or full.split("\\")[-1]] = full.lstrip("\\") if self.usings < 2 else MANY
            return True
        if t == "property_declaration":
            for p in self.kids(c, "property_element"):
                self.field(owner, self.text(p.named_children[0] if p.named_children else p).lstrip("$"), self.type(self.text(c.child_by_field_name("type"))))
            return True
        if t == "assignment_expression":
            left, right = c.child_by_field_name("left"), c.child_by_field_name("right")
            if right is not None:
                self.node(right, owner, fn, test)
            made = self.type(self.text(next((k for k in right.named_children if k.type in ("name", "qualified_name")), None))) if right is not None and right.type == "object_creation_expression" else ""
            if left is not None and left.type == "variable_name":
                self.bind(self.text(left), made)
                self.scopes[-1].setdefault(self.text(left), made)
            elif m := re.fullmatch(r"\$this->(\w+)", self.text(left)):
                self.field(owner, m[1], made) if made or all(p != self.f.path for _, p in self.x.fields.get((owner, m[1]), ())) else None
            return True
        if t == "function_call_expression":
            g = c.child_by_field_name("function")
            if g is not None and g.type in ("name", "qualified_name"):
                self.call(fn, test, g, self.text(g).split("\\")[-1], "" if g.type == "name" else self.text(g), "free", self.count(c))
        elif t in ("member_call_expression", "nullsafe_member_call_expression"):
            nm, o = c.child_by_field_name("name"), self.text(c.child_by_field_name("object"))
            q = f"self:{owner}" if o == "$this" else f"self:{owner}|{o[7:]}" if re.fullmatch(r"\$this->\w+", o) else self.receiver(o, owner) if o.startswith("$") else MANY
            self.call(fn, test, nm or c, self.text(nm), q, "method", self.count(c))
        elif t == "scoped_call_expression":
            nm, s = c.child_by_field_name("name"), self.text(c.child_by_field_name("scope"))
            self.call(fn, test, nm or c, self.text(nm), f"self:{owner}" if s in ("self", "static") else f"super:{owner}" if s == "parent" else s, "method", self.count(c))
        elif t == "object_creation_expression":
            made = self.type(self.text(next((k for k in c.named_children if k.type in ("name", "qualified_name")), None)))
            if made:
                self.call(fn, test, c, made.split("\\")[-1], made, "new")
        return False

    def n_shell(self, c, owner: str, fn: int, test: bool) -> bool:
        if c.type == "command":
            n = c.child_by_field_name("name")
            nm = self.text(n)
            if nm in ("source", "."):
                a = next(iter(c.children_by_field_name("argument")), None)
                s = self.text(a).strip("\"'")
                own = re.search(r"dirname|BASH_SOURCE|\$0|\$\{0|rev-parse", s) or any(re.search(rf"\b{v}=.{{0,120}}(?:dirname|BASH_SOURCE|\$0|\$\{{0|rev-parse)", self.f.text) for v in re.findall(r"\$\{?(\w+)", s))
                tail = re.split(r"[})]\"?/?|\$\w+/?", s)[-1].lstrip("/\"") if "$" in s else s
                if tail and ("$" not in s or own):
                    self.imports[f"#{tail}"] = tail
                return True
            self.call(fn, test, n or c, nm, "", "free")
        return False

    def n_zig(self, c, owner: str, fn: int, test: bool) -> bool:
        t = c.type
        if t == "test_declaration":
            self.x.test_lines[self.f.path] += c.end_point[0] - c.start_point[0] + 1
            self.walk(c, owner, fn, True)
            return True
        if t == "variable_declaration":
            nm = self.text(next(iter(self.kids(c, "identifier")), None))
            s = self.text(c)
            k = next(iter(self.kids(c, "struct_declaration", "union_declaration", "enum_declaration", "opaque_declaration")), None)
            m = re.search(r"=\s*@import\(\s*\"([^\"]+)\"\s*\)((?:\.\w+)*)\s*;", s) if k is None else None
            if m and fn < 0:
                self.imports[nm] = m[1] + (f"#{m[2].split('.')[-1]}" if m[2] else "#*") if nm not in self.imports else MANY
                return True
            if k is not None:
                self.define(c, nm, "", "class", test)
                for f in self.kids(k, "container_field"):
                    self.field(nm, self.text(f.child_by_field_name("name")), self.type(self.text(f.child_by_field_name("type"))))
                self.chain.append(nm)
                self.walk(k, nm, fn, test)
                self.chain.pop()
                return True
            if fn >= 0:
                self.walk(c, owner, fn, test)
                made = re.search(r"=\s*([A-Z]\w*)\s*\{", s)
                self.bind(nm, made[1] if made else "")
                return True
        if t == "call_expression":
            g = c.child_by_field_name("function")
            if g is not None and g.type == "identifier":
                nm = self.text(g)
                self.call(fn, test, g, nm, self.local(nm), "free")
            elif g is not None and g.type == "field_expression":
                m = g.child_by_field_name("member")
                self.call(fn, test, m or g, self.text(m), self.receiver(self.text(g.child_by_field_name("object")), owner), "method")
        return False


# ---------------------------------------------------------------- what a file can name


_IMPLICIT = {"C", "C#", "Kotlin", "Scala", "Swift", "Ruby"}  # a call without a receiver can be a method of this


def namespaces(x) -> None:
    """int app::run() is a function of the namespace app, and not of a type. Only the whole index says which it is."""
    types = {d.name for d in x.defs if d.kind in ("class", "interface")}
    spaces = {s for d in x.defs if d.space for s in d.space.split("::")} | {s for a in x.alias.values() for s in a}
    for d in x.defs:
        if d.key is not None and d.owner and "." not in d.owner and d.kind in ("function", "method") and d.owner not in types and d.owner in spaces and d.path.endswith(_C_FILES):
            d.space, d.owner, d.kind = "::".join(s for s in (d.space, d.owner) if s), "", "function"
            d.outer = ""


_C_FILES = (".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".hh", ".cu", ".cuh")
_PRIVATE = re.compile(r"\b(?:private|fileprivate)\b")


class More:
    """The proofs of these languages. `r` is the resolver, with the definitions by name, file, and owner. What is not sure is not a proof."""

    def __init__(self, r: _Resolver) -> None:
        self.r, self.x = r, r.x
        self.tails: dict[str, list[str]] = defaultdict(list)
        for p in r.paths:
            self.tails[PurePosixPath(p).name].append(p)
        names = {f.path for f in r.r.files}
        self.targets = sorted({os.path.normpath(os.path.join(os.path.dirname(f.path), m)) for f in r.r.files if f.path.endswith("Package.swift") and f.data for m in re.findall(r"\bpath:\s*\"([^\"]+)\"", f.text)}, key=len, reverse=True)
        self.mains = Counter(os.path.dirname(f.path) for f in r.r.files if f.kind == "source" and f.lang == "Swift" and (f.path.endswith("/main.swift") or b"@main" in f.data or b"@UIApplicationMain" in f.data or b"@NSApplicationMain" in f.data))
        self.packages = {os.path.dirname(p) for p in names if p == "Package.swift" or p.endswith("/Package.swift")}
        self.apps = sorted(self.mains, key=len, reverse=True)
        self.roots = {os.path.dirname(p) for p in names if PurePosixPath(p).name in ("Gemfile", "composer.json", "Package.swift") or p.endswith(".gemspec")}
        self.decl: dict[tuple[str, str], set[str]] = defaultdict(set)  # (type, function): the files that declare it
        for p, rows in self.x.declared.items():
            for k in rows:
                self.decl[k].add(p)
        self.called: dict[str, dict[str, str]] = defaultdict(dict)  # an alias: the file, and what it stands for there
        for p, also in self.x.alias.items():
            for k, v in also.items():
                self.called[k][p] = v

    def declares(self, key: tuple[str, str], ctx: str) -> set[str]:
        """The files that declare a function, of this one and of those that it includes."""
        rows = self.decl.get(key)
        if not rows:
            return set()
        vis = self.seen(ctx)
        return {p for p in rows if p == ctx or p in vis}

    # ------------------------------------------------ files

    def file(self, inc: str, ctx: str) -> str:
        """The file of an include, a require, or a source. Empty if two could be meant, or if it can be a file of a library."""
        system = inc.startswith("<")
        inc = os.path.normpath(inc.lstrip("<")).replace(os.sep, "/")
        here = os.path.normpath(os.path.join(os.path.dirname(ctx), inc)).replace(os.sep, "/")
        g = self.r.lang[ctx]
        ends = ("", ".rb") if g == "Ruby" else ("",)
        if not system:
            for e in ends:
                if here + e in self.r.paths:
                    return here + e
        if g in ("Zig", "Ruby") and inc.startswith("."):
            return ""
        if g == "Zig":
            return ""
        name = PurePosixPath(inc).name
        found = [p for e in ends for p in self.tails.get(name + e, []) if p == inc + e or p.endswith("/" + inc + e)]
        if g == "Ruby":  # require looks in the lib folder of the project
            home = self.root(ctx)
            found = [p for p in found if p in (f"{home}lib/{inc}{e}" for e in ends) or p in (home + inc + e for e in ends)]
        if system:  # <app/store.h> is found in a folder of includes, and <string.h> is of the system
            found = [p for p in found if f"/{p}".endswith(("/include/" + inc, "/inc/" + inc, "/includes/" + inc, "/src/" + inc)) or p == inc] if "/" in inc else [p for p in found if f"/{p}".endswith("/include/" + inc) and inc not in _SYSTEM]
        if len(found) > 1:  # the nearest, if one is nearer than the others
            def shared(p: str) -> int:
                return len(os.path.commonpath([p, ctx]))
            found.sort(key=lambda p: -shared(p))
            if shared(found[0]) == shared(found[1]):
                return ""
        return found[0] if found else ""

    @cache  # noqa: B019 - one object for one capture
    def root(self, p: str) -> str:
        """The project that a file is in, by the nearest manifest of a package."""
        for q in PurePosixPath(p).parents:
            d = "" if str(q) == "." else str(q)
            if d in self.roots:
                return d + "/" if d else ""
        return ""

    @cache  # noqa: B019
    def includes(self, p: str) -> tuple[str, ...]:
        return tuple(q for k, v in self.x.imports.get(p, {}).items() if k.startswith("#") and (q := self.file(v, p)))

    @lru_cache(maxsize=6_000)  # noqa: B019 - the calls of one file come together
    def seen(self, ctx: str) -> frozenset[str]:
        """The files that this one includes, requires, or sources, also through others."""
        out: set[str] = set()
        stack = [ctx]
        while stack and len(out) < 3000:
            for q in self.includes(stack.pop()):
                if q not in out and q != ctx:
                    out.add(q)
                    stack.append(q)
        return frozenset(out)

    @lru_cache(maxsize=6_000)  # noqa: B019
    def using(self, ctx: str) -> frozenset[str]:
        """The namespaces that this file, or one that it includes, opens."""
        return frozenset(v for p in (ctx, *self.seen(ctx)) if p in self.opens for v in self.opens[p])

    @cached_property
    def opens(self) -> dict[str, list[str]]:
        return {p: vs for p, m in self.x.imports.items() if (vs := [v for k, v in m.items() if k.startswith("*")])}

    @cache  # noqa: B019
    def module(self, p: str) -> str:
        """A Swift module: Sources/Name, the folder of an app, or the folder at the top."""
        parts = PurePosixPath(p).parts
        for i, x in enumerate(parts[:-2]):
            if x in ("Sources", "Tests"):
                return "/".join(parts[: i + 2])
        for a in self.targets:
            if p.startswith(a + "/"):
                return a
        for a in self.apps:
            if not a or p.startswith(a + "/"):
                return p if self.mains[a] > 1 else a + "/"  # two programs in one folder
        if any(d == "" or p.startswith(d + "/") for d in self.packages):
            return os.path.dirname(p) or p  # a package whose manifest does not say where its targets are
        if len(parts) > 2 and parts[0] in ("Apps", "apps", "Modules", "Packages", "Features", "Targets", "Projects", "Frameworks", "Libraries", "Examples"):
            return "/".join(parts[:2])
        return parts[0] if len(parts) > 1 else ""

    def linked(self, a: str, b: str) -> bool:
        """Can two files be parts of one program? For languages in which all files share their names."""
        return a == b or b in self.seen(a) or a in self.seen(b) or (self.root(a) == self.root(b) and (self.roots and self.root(a) != "" or "" in self.roots))

    # ------------------------------------------------ types

    @staticmethod
    def full(c: Def, sep: str) -> str:
        return sep.join(x for x in (c.space.replace("\\", sep).replace("::", sep), c.outer.replace(".", sep), c.name) if x)

    def classes(self, t: str, ctx: str, space: str = "", outer: str = "", depth: int = 0) -> list[Def] | None:
        """The types that a name means in this place. Empty for a type that is not ours, and None if it is not known."""
        g = self.r.lang[ctx]
        t = t.lstrip("^")
        segs = [s for s in re.split(r"::|\.|\\", t) if s]
        if not segs or depth > 4:
            return None
        name = segs[-1]
        cands = self.r.classes.get((g, name), [])
        imports = self.x.imports.get(ctx, {})
        chain = [s for s in outer.split(".") if s]
        around = [".".join(chain[:i]) for i in range(len(chain), -1, -1)]  # from the inside to the outside
        if g == "C":
            found = self._c_classes(segs, ctx, space, around, cands, depth)
        elif g in ("C#", "Kotlin", "Scala", "PHP"):
            found = self._packages(t, segs, ctx, space, around, cands, imports, g, depth)
        elif g == "Swift":
            mods = {self.module(ctx)}
            others = {self.module(c.path) for c in cands} - mods
            others = {m for m in others if f"*{PurePosixPath(m).name}" in imports and (m in self.targets or PurePosixPath(m).parent.name == "Sources")}
            cands = [c for c in cands if (c.path == ctx or not _PRIVATE.search(c.sign.split(name)[0])) and (self.module(c.path) in mods or (self.module(c.path) in others and re.search(r"\b(?:public|open)\b", c.sign.split(name)[0])))]
            pre = ".".join(segs[:-1])
            found = None
            for o in around:
                want = ".".join(x for x in (o, pre) if x)
                found = [c for c in cands if c.outer == want]
                if found:
                    break
            if not found and len(segs) == 2 and any(PurePosixPath(m).name == segs[0] for m in mods | others):  # Module.Type
                found = [c for c in cands if not c.outer]
        elif g == "Ruby":
            found = []
            parts = [*(space.split("::") if space else []), *chain]
            for i in range(len(parts), -1, -1):  # from the inside to the outside
                want = "::".join([*parts[:i], *segs])
                found = [c for c in cands if self.full(c, "::") == want and self.linked(ctx, c.path)]
                if found:
                    break
        elif g == "Zig":
            if name in imports:
                p, _, sym = imports[name].partition("#")
                q = self.file(p, ctx) if imports[name] != MANY else ""
                found = [c for c in self.r.classes.get((g, sym), []) if c.path == q and not c.outer]
            else:
                found = next((f for o in around if (f := [c for c in cands if c.path == ctx and c.outer == o])), [])
        else:
            return None
        if found and len(found) > 1:
            parts_ = g == "Ruby" or (g == "C#" and all(re.search(r"\bpartial\b", c.sign) for c in found))
            if not parts_ or len({(c.space, c.outer) for c in found}) > 1:
                return None
        return found

    def _packages(self, t: str, segs: list[str], ctx: str, space: str, around: list[str], cands: list[Def], imports: dict[str, str], g: str, depth: int) -> list[Def] | None:
        sep, name = ("\\" if g == "PHP" else "."), segs[-1]
        stars = {v for k, v in imports.items() if k.startswith("*")}
        spaces = [space]
        if g == "C#":  # a namespace sees those around it
            parts = space.split(".")
            spaces = [".".join(parts[:i]) for i in range(len(parts), 0, -1)] + [""]
        here = [c for c in cands if c.path == ctx or not _PRIVATE.search(c.sign.split(name)[0])]
        if len(segs) == 1:
            for o in around:
                if o and (f := [c for c in here if c.outer == o and c.space == space]):
                    return f
            if imports.get(name) == MANY:
                return None
            if name in imports:
                real = imports[name].replace("\\", sep)
                return [c for c in self.r.classes.get((g, real.split(sep)[-1]), []) if self.full(c, sep) == real]
            if g == "PHP":
                f = [c for c in here if c.space == space and not c.outer]
                return f if space else [c for c in f if c.path == ctx or self.linked(ctx, c.path)]
            for s in spaces:
                if f := [c for c in here if c.space == s and not c.outer]:
                    return f
            return [c for c in here if c.space in stars and not c.outer] if len({c.space for c in here if c.space in stars and not c.outer}) < 2 else None
        # Outer.Inner, an alias, or a full path
        fulls = {sep.join(segs)} if not (g == "PHP" and not t.startswith("\\")) else {sep.join(x for x in (space, *segs) if x)}
        if imports.get(segs[0]) == MANY:
            return None
        if segs[0] in imports:
            fulls = {sep.join([imports[segs[0]].replace("\\", sep), *segs[1:]])}
        elif g == "C#":
            fulls |= {f"{s}.{sep.join(segs)}" for s in [*spaces, *stars] if s}
        elif g in ("Kotlin", "Scala"):
            fulls |= {f"{s}.{sep.join(segs)}" for s in [space, *stars] if s}
        found = [c for c in here if self.full(c, sep) in fulls]
        if not found and g != "PHP":
            head = self.classes(segs[0], ctx, space, around[0], depth + 1)
            if head and len(head) == 1:
                want = ".".join(x for x in (head[0].outer, *segs[:-1]) if x)
                found = [c for c in here if c.space == head[0].space and c.outer == want]
        return found

    def aliases(self, name: str, ctx: str) -> str | None:
        """What an alias of this file or of one that it includes stands for. "?" if they differ."""
        rows = self.called.get(name)
        got = {v for p, v in rows.items() if p == ctx or p in self.seen(ctx)} if rows else set()
        return None if not got else next(iter(got)) if len(got) == 1 else MANY

    def spaces(self, ctx: str, space: str) -> list[str]:
        """The namespaces that a place sees without a prefix, the inner ones first."""
        parts = space.split("::") if space else []
        return ["::".join(parts[:i]) for i in range(len(parts), -1, -1)]

    def _c_classes(self, segs: list[str], ctx: str, space: str, around: list[str], cands: list[Def], depth: int) -> list[Def] | None:
        if segs[0] == "std":
            return []
        if len(segs) == 1 or segs[0] not in {s for c in cands for s in (*c.space.split("::"), *c.outer.split("."))}:
            real = self.aliases(segs[0], ctx)
            if real is not None and (len(segs) > 1 or real.split("::")[-1] != segs[0] or "::" in real):
                return None if real == MANY else self._c_exact([*real.split("::"), *segs[1:]], ctx, depth)
        vis = self.seen(ctx)
        found = [c for c in cands if c.path == ctx] + [c for c in cands if c.path in vis]
        if len(segs) > 1:
            # app::Store can be app::v1::Store, or a type in a type. Each name that is written must be there, in this order.
            def fits(c: Def) -> bool:
                have = [s for s in (*c.space.split("::"), *c.outer.split(".")) if s]
                for s in segs[:-1]:
                    if s not in have:
                        return False
                    have = have[have.index(s) + 1 :]
                return True
            ok = [c for c in found if fits(c)]
            return ok if ok or not found else None
        for o in around:
            if o and (f := [c for c in found if c.outer == o]):
                return f
        using = self.using(ctx)
        for s in self.spaces(ctx, space):
            if f := [c for c in found if c.space == s and not c.outer]:
                return f
        f = [c for c in found if not c.outer and any(c.space == u or c.space.endswith("::" + u) for u in using)]
        return f or (None if found else [])

    def _c_exact(self, segs: list[str], ctx: str, depth: int) -> list[Def] | None:
        return self._c_classes(segs, ctx, "", [""], self.r.classes.get(("C", segs[-1]), []), depth + 1) if depth < 4 and segs[0] != "std" else [] if segs[0] == "std" else None

    # ------------------------------------------------ members

    def near(self, cls: Def, d: Def) -> bool:
        """Is this method in the body of the type, or in another part of it?"""
        g = self.r.lang[cls.path]
        own = ".".join(x for x in (cls.outer, cls.name) if x)
        if g == "C":
            same = d.space == cls.space or d.space.endswith("::" + cls.space) or cls.space.endswith("::" + d.space) or not d.space or not cls.space
            return same and (d.outer == own or own.endswith("." + d.outer) or d.outer == cls.name) and (cls.path == d.path or cls.path in self.seen(d.path))
        if g == "Ruby":
            return self.full_owner(d, "::") == self.full(cls, "::") and (cls.path == d.path or self.linked(cls.path, d.path))
        if d.outer != own or d.space != cls.space:
            return False
        if cls.path == d.path:
            return True
        if g == "Swift":
            return self.module(cls.path) == self.module(d.path) and not _PRIVATE.search(d.sign.split(d.name)[0])
        return g == "C#" and bool(re.search(r"\bpartial\b", cls.sign)) and any(re.search(r"\bpartial\b", k.sign) and k.path == d.path and k.space == cls.space and k.outer == cls.outer for k in self.r.classes.get((g, cls.name), []))

    @staticmethod
    def full_owner(d: Def, sep: str) -> str:
        return sep.join(x for x in (d.space, d.outer.replace(".", sep)) if x) or d.owner

    def methods(self, classes: list[Def], name: str) -> list[Def]:
        g = self.r.lang[classes[0].path] if classes else ""
        return list({d.id: d for c in classes for d in self.r.by_owner.get((g, c.name, name), []) if self.near(c, d)}.values())

    def mine(self, c: Call, me: Def | None) -> list[Def] | None:
        """The type that this means in the function of a call."""
        owner = me.outer.split(".")[-1] if me and me.outer else ""
        if not me or not owner:
            return None
        g = self.r.lang[c.path]
        outer = ".".join(me.outer.split(".")[:-1])
        if g == "C":
            vis = self.seen(c.path)
            ks = [k for k in self.r.classes.get((g, owner), []) if (k.path == c.path or k.path in vis) and (k.outer == outer or not outer) and (k.space == me.space or not me.space or k.space.endswith("::" + me.space) or me.space.endswith("::" + k.space))]
            return ks if len(ks) == 1 else None
        if g == "Ruby":
            return [k for k in self.r.classes.get((g, owner), []) if self.full(k, "::") == self.full_owner(me, "::") and self.linked(c.path, k.path)] or None
        ks = [k for k in self.r.classes.get((g, owner), []) if k.outer == outer and k.space == me.space and (k.path == c.path or g == "Swift" and self.module(k.path) == self.module(c.path))]
        return ks if len(ks) == 1 else None

    def functions(self, name: str, c: Call) -> list[Def]:
        g, ctx = self.r.lang[c.path], c.path
        cs = [d for d in self.r.by.get((g, name), []) if not d.owner and d.kind not in ("class", "interface")]
        # A function in a function can be named only there, and the nearest one is meant.
        near = [(h.start if h else -1, d) for d in cs for h in [self.r.around(d)] if d.path == ctx and (h is None or h.start <= c.line <= h.end)]
        here = [d for s, d in near if s == max(s for s, _ in near)]
        cs = [d for d in cs if self.r.around(d) is None]
        imports = self.x.imports.get(ctx, {})
        if g == "C":
            return self._c_functions(cs, here, c)
        if g == "PHP":
            if name in imports:
                return [d for d in cs if f"{d.space}\\{d.name}".lstrip("\\") == imports[name]]
            return [d for d in cs if d.space == c.space and (d.path == ctx or bool(d.space) or self.linked(ctx, d.path))]
        if here:
            return here
        cs = [d for d in cs if not _PRIVATE.search(d.sign.split(name)[0])]
        vis = self.seen(ctx)
        if g in ("Shell", "Ruby"):
            return [d for d in cs if d.path in vis]
        if g in ("Kotlin", "Scala"):
            stars = {v for k, v in imports.items() if k.startswith("*")}
            if name in imports:
                return [d for d in cs if f"{d.space}.{d.name}" == imports[name] and not d.outer]
            return [d for d in cs if not d.outer and (d.space == c.space or d.space in stars)]
        if g == "Swift":
            return [d for d in cs if not d.outer and self.module(d.path) == self.module(ctx)]
        return []

    def _c_functions(self, cs: list[Def], here: list[Def], c: Call) -> list[Def]:
        vis = self.seen(c.path)
        heads = self.declares(("", c.name), c.path)
        found = here + [d for d in cs if d.path in vis and d not in here]
        found += [d for d in cs if d not in found and not d.static and d.kind == "function" and heads and (heads - {c.path}) & self.seen(d.path)]
        if not found:
            return []
        using = self.using(c.path)
        sees = self.spaces(c.path, c.space)
        for s in sees:
            # A declaration in an inner namespace hides what is outside, also if its definition is not here.
            level = [d for d in found if d.space == s]
            if s == "":
                level += [d for d in found if d.space and any(d.space == u or d.space.endswith("::" + u) for u in using)]
            if level:
                return level
            if any(p == c.path or p in vis for p, sp, *_ in self.x.protos.get(("", c.name), ()) if sp == s and s):
                return []
        return []

    def overload(self, found: list[Def], c: Call, owners: set[str]) -> list[Def]:
        """In C++, the one overload that takes this number of arguments. Headers have the defaults, and overloads that are defined elsewhere."""
        if not found or any(d.kind in ("macro", "const", "class", "interface") for d in found) or c.path.endswith(".c"):
            return found
        vis = self.seen(c.path)
        sigs: dict[str, list[int]] = {}
        rows = [(d.lo, d.hi, d.key) for d in found] + [(lo, hi, key) for o in owners for p, _, lo, hi, key in self.x.protos.get((o, c.name), ()) if p == c.path or p in vis]
        for lo, hi, key in rows:
            s = sigs.setdefault(key, [lo, hi])
            s[0], s[1] = min(s[0], lo), max(s[1], hi)
        fits = [k for k, (lo, hi) in sigs.items() if c.n < 0 or lo <= c.n <= hi]
        return [d for d in found if d.key == fits[0]] if len(fits) == 1 else []

    # ------------------------------------------------ a call

    def call(self, c: Call, cs: list[Def]) -> tuple[list[Def], bool]:
        found, sure = self._call(c, cs)
        if sure and self.r.lang[c.path] == "C" and found:
            got = self.overload(found, c, {d.owner for d in found})
            return (got, True) if got else (found, False)
        return found, sure

    def _call(self, c: Call, cs: list[Def]) -> tuple[list[Def], bool]:
        g, ctx = self.r.lang[c.path], c.path
        methods = [d for d in cs if d.owner]
        me = self.x.defs[c.caller] if c.caller >= 0 else None
        imports = self.x.imports.get(ctx, {})
        if c.form == "new":
            if g == "Ruby" and c.qual in _RUBY:
                return [], False
            return self.classes(c.qual, ctx, c.space, c.outer) or [], True
        if c.form == "free" and c.qual == MANY:
            return [], False
        if c.form == "free":
            own = self.mine(c, me)
            if g == "Kotlin" and me and me.owner and me.outer.split(".")[-1] != me.owner:
                k = self.classes(me.owner, ctx, c.space)
                if not k or len(k) > 1 or None in self.r.kin.chain(k[0]):
                    return self.functions(c.name, c), False
                if got := self.methods(k, c.name) or self.r.kin.find(k[0], c.name):
                    return self._bound(got, methods)
            if g in _IMPLICIT and me and me.outer:
                if own is None:
                    return [], False  # its type is not known, so that a method of it can be meant
                if g == "C" and self.aliases(c.name, ctx) is not None:
                    return methods, False  # using Base::name
                got = self._kind(self.methods(own, c.name), me, g) or (self._kind(self.r.kin.find(own[0], c.name, above=True) or self.r.kin.joined(own[0], c.name), me, g) if len(own) == 1 else [])
                if got:
                    return self._bound(got, methods)
                names = {own[0].name, *(t.name for t in self.r.kin.chain(own[0]) if t is not None)}
                if any(self.declares((n, c.name), ctx) for n in names):
                    return methods, False  # declared in the type, and defined elsewhere
                if any((n, c.name) in self.x.fields for n in names) or len(me.outer.split(".")) > 1 and g != "C":
                    return self.functions(c.name, c), False
                if None in self.r.kin.chain(own[0]):
                    return self.functions(c.name, c), False  # a type of a library can have it
            if c.name[:1].isupper() and g in ("Kotlin", "Swift", "Scala", "C") and (k := self.classes(c.name, ctx, c.space, c.outer)):
                return k, True
            if g == "PHP" and c.qual:
                full = c.qual.lstrip("\\")
                fulls = {full} if c.qual.startswith("\\") else {f"{c.space}\\{full}".lstrip("\\"), *([imports[full.split("\\")[0]] + full[len(full.split("\\")[0]) :]] if full.split("\\")[0] in imports else [])}
                return [d for d in cs if not d.owner and f"{d.space}\\{d.name}".lstrip("\\") in fulls], True
            # A function of the project can be one more overload of a function of the standard library.
            return self.functions(c.name, c), c.name not in _STANDARD.get(g, ())
        if c.form == "path":
            segs = c.qual.split("::")
            if segs[0] == "std":
                return [], True
            k = self.classes(c.qual, ctx, c.space, c.outer)
            if k:
                return self._bound(self.methods(k, c.name) or (self.r.kin.find(k[0], c.name) if len(k) == 1 else []), methods)
            real = self.aliases(segs[0], ctx)
            segs = segs if real is None else [*real.split("::"), *segs[1:]]
            vis = self.seen(ctx)
            heads = self.declares(("", c.name), ctx)
            fs = [d for d in cs if not d.owner and d.kind == "function" and (d.path == ctx or d.path in vis or (not d.static and heads and (heads - {ctx}) & self.seen(d.path)))]
            return [d for d in fs if _within(segs, d.space.split("::"))], True
        q = c.qual
        if q.startswith("super:"):
            own = self.mine(c, me)
            up = self.r.kin.find(own[0], c.name, above=True) if own and len(own) == 1 else []
            return (up, True) if up else (methods, False)
        if q.startswith("self:"):
            owner, _, fld = q[5:].partition("|")
            own = self.mine(c, me)
            if own is None:
                return methods, False
            if not fld and g == "C" and self.aliases(c.name, ctx) is not None:
                return methods, False
            if not fld:
                got = self._kind(self.methods(own, c.name), me, g) or (self._kind(self.r.kin.find(own[0], c.name, above=True) or self.r.kin.joined(own[0], c.name), me, g) if len(own) == 1 else [])
                return self._bound(got, methods)
            return self._field(own, fld, c, methods)
        if q.startswith("@"):
            t, _, fld = q[1:].partition("|")
            if t.startswith("^") and c.dot and not fld:
                return [], False  # a method of the pointer
            k = self.classes(t, ctx, c.space, c.outer)
            if k is None:
                return methods, False
            if not k:
                return [], False
            if fld:
                return self._field(k, fld, c, methods)
            return self._bound(self._values(k, c, g), methods)
        if q == MANY:
            return methods, False
        if g == "Zig" and q in imports:
            p, _, sym = imports[q].partition("#")
            f = self.file(p, ctx) if imports[q] != MANY else ""
            if sym == "*":
                return [d for d in cs if d.path == f and not d.owner], True
            return [d for d in cs if d.path == f and d.owner == sym], True
        k = self.classes(q, ctx, c.space, c.outer)
        if k:
            got = [d for d in self.methods(k, c.name) if g != "Ruby" or d.on_class] or (self.r.kin.find(k[0], c.name) if len(k) == 1 and g != "Ruby" else [])
            return self._bound(got, methods)
        return ([], False) if k == [] and q[:1].isupper() else (methods, False)

    def _kind(self, found: list[Def], me: Def | None, g: str) -> list[Def]:
        """In Ruby, a method of an object does not call a method of its class by its name alone."""
        return [d for d in found if g != "Ruby" or me is None or d.on_class == me.on_class]

    def _values(self, k: list[Def], c: Call, g: str) -> list[Def]:
        got = [d for d in self.methods(k, c.name) if g != "Ruby" or not d.on_class]
        return got or (self.r.kin.find(k[0], c.name) if len(k) == 1 else [])

    def _bound(self, found: list[Def], methods: list[Def]) -> tuple[list[Def], bool]:
        if not found:
            return methods, False
        loose = any(d.loose or (d.owner, "*") in self.x.loose or any((o, d.name) in self.x.loose for o in (d.owner, *self.over(d.owner))) for d in found)
        return found, not loose

    @cached_property
    def up(self) -> dict[str, set[str]]:
        out: dict[str, set[str]] = defaultdict(set)
        for (p, t), bs in self.x.bases.items():
            if self.r.lang.get(p) == "C":
                out[t.split("::")[-1].split(".")[-1]] |= {b.split("::")[-1].split("<")[0].strip() for b in bs}
        return out

    @cache  # noqa: B019
    def over(self, name: str) -> frozenset[str]:
        """The types above a C++ type. One of them can declare a method virtual, and the type itself need not say it again."""
        out: set[str] = set()
        stack = [name]
        while stack:
            for b in self.up.get(stack.pop(), ()):
                if b not in out:
                    out.add(b)
                    stack.append(b)
        return frozenset(out)

    def _field(self, owners: list[Def], fld: str, c: Call, methods: list[Def]) -> tuple[list[Def], bool]:
        o = owners[0]
        paths = {k.path for k in owners}
        rows = {(t, p) for t, p in self.x.fields.get((o.name, fld), set()) if p in paths or p == c.path}
        types = {t for t, _ in rows}
        if len(types) != 1 or MANY in types or len([d for d in self.x.defs_named(o.name) if d.path in paths]) > len(owners):
            return methods, False
        t = next(iter(types))
        if t.startswith("^") and c.dot:
            return [], False
        k = self.classes(t, o.path, o.space, ".".join(x for x in (o.outer, o.name) if x))
        if k is None:
            return methods, False
        return self._bound(self._values(k, c, self.r.lang[c.path]), methods) if k else ([], False)


def _within(written: list[str], have: list[str]) -> bool:
    """app::util::f is written in full, or with the last names of its namespace."""
    return have[-len(written) :] == written or (have[: len(written)] == written)


_RUBY = set("String Array Hash Integer Float Symbol Object Module Class Kernel Time Date File Dir IO Struct Thread Mutex Queue Set Range Regexp Proc Method Exception StandardError Comparable Enumerable Process Random Rational Complex Encoding Data".split())
_STANDARD = {
    "Swift": set("abs assert assertionFailure ceil cos debugPrint dump exp fabs fatalError floor fmax fmin hypot log log2 max min numericCast pow precondition preconditionFailure print readLine repeatElement round sequence sin sqrt stride swap tan trunc type unsafeBitCast withExtendedLifetime withUnsafeBytes withUnsafePointer zip NSLog DispatchQueue".split()),
    "Kotlin": set("abs apply arrayOf assert async buildList buildMap buildString check checkNotNull coroutineScope delay emptyList emptyMap error flow lazy launch listOf listOfNotNull mapOf max maxOf min minOf mutableListOf mutableMapOf mutableSetOf print println repeat require requireNotNull round run runBlocking runCatching sequence setOf synchronized withContext".split()),
    "Scala": set("assert assume implicitly locally max min print printf println require identity".split()),
    "C": set("abs ceil exp fabs floor fmax fmin free log malloc max memcpy memset min move pow printf round sqrt swap".split()),
}
_SYSTEM = {"assert.h", "ctype.h", "errno.h", "fcntl.h", "float.h", "inttypes.h", "limits.h", "locale.h", "math.h", "memory.h", "pthread.h", "setjmp.h", "signal.h", "stdarg.h", "stdatomic.h", "stdbool.h", "stddef.h", "stdint.h", "stdio.h", "stdlib.h", "string.h", "strings.h", "threads.h", "time.h", "unistd.h", "wchar.h", "dlfcn.h", "poll.h", "sched.h", "semaphore.h", "termios.h"}
