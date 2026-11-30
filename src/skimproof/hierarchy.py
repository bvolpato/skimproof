"""What a type gets from the types that it extends, and what a mixin gets from the classes that join it.

An inherited method is proved only if each type on the way to it is of this repository: a type of a library before it can have a method of the same name.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .syntax import Def, Index

# In these, a class can take methods of a class that does not know it, so `self` can mean a class that joins several.
MIXINS = {"Python", "Ruby", "PHP"}
# These bring no method that a project names. A name of Python counts only if it is imported from where it is.
HARMLESS = {
    "C#": {"object", "Object"}, "Java": {"Object"}, "Kotlin": {"Any"}, "Scala": {"AnyRef", "Any", "Product", "Serializable"}, "JS": {"Object"}, "Ruby": {"Object", "BasicObject"},
    "Swift": {"AnyObject", "Codable", "Decodable", "Encodable", "Equatable", "Hashable", "Sendable", "Identifiable", "Comparable", "CaseIterable", "CustomStringConvertible", "Error", "RawRepresentable", "String", "Int", "ObservableObject"},
    "Python": {"object"},
}
PLAIN = {("typing", "Generic"), ("typing", "Protocol"), ("typing_extensions", "Protocol"), ("abc", "ABC")}


class Hierarchy:
    def __init__(self, x: Index, types: Callable[[str, Def], list[Def] | None], methods: Callable[[list[Def], str], list[Def]], lang: Callable[[str], str]) -> None:
        self.x, self.types, self.methods, self.lang = x, types, methods, lang
        self._parents: dict[int, list[Def | None]] = {}
        self._chain: dict[int, list[Def | None]] = {}
        self._children: dict[int, list[Def]] | None = None
        self._below: dict[int, list[Def]] = {}
        self._deep = 0
        self.by_name: dict[tuple[str, str], list[Def]] = defaultdict(list)
        for d in x.defs:
            if d.kind in ("class", "interface") and not d.test:
                self.by_name[d.path, d.name].append(d)

    def parents(self, c: Def) -> list[Def | None]:
        """The types that a type extends, in order. None for one that is not of this repository, or that is not known."""
        if c.id not in self._parents:
            self._parents[c.id] = []
            out: list[Def | None] = []
            g, imports = self.lang(c.path), self.x.imports.get(c.path, {})
            for t in self.x.bases.get((c.path, c.name), []):
                found = self.types(t, c)
                if not found:
                    where = imports.get(t, "").partition("#") if "." not in t else (imports.get(t.split(".")[0], "").partition("#")[0], "#", t.split(".")[-1])
                    if (t in HARMLESS.get(g, ()) and t not in imports) or (g == "Python" and (where[0], where[2]) in PLAIN) or (g == "C#" and len(t) > 1 and t.rpartition(".")[2][0] == "I" and t.rpartition(".")[2][1:2].isupper()):
                        continue  # in C#, an interface brings no method that a call without a receiver can mean
                out.append(found[0] if found and len({d.id for d in found}) == 1 and found[0].id != c.id else None)
            self._parents[c.id] = out
        return self._parents[c.id]

    def chain(self, c: Def) -> list[Def | None]:
        """The type, and all that it extends, each one time, in the order in which a method is looked for."""
        if c.id in self._chain:
            return self._chain[c.id]
        self._chain[c.id] = [c]  # for a circle
        out: list[Def | None] = [c]
        self._deep += 1
        for p in self.parents(c) if self._deep < 60 else [None]:
            for q in self.chain(p) if p is not None else [None]:
                if q is not None and q in out:
                    out.remove(q)  # the last place, as Python orders a diamond
                out.append(q)
                if len(out) > 80:
                    out.append(None)  # nobody reads that far
                    break
            if out[-1] is None and len(out) > 80:
                break
        self._deep -= 1
        self._chain[c.id] = out
        return out

    def find(self, c: Def, name: str, above: bool = False) -> list[Def]:
        """The method that a value of this type has. Empty if it has none, or if a type of a library can have it first."""
        if self.lang(c.path) == "Go":
            return self._shallowest(c, name)
        got = self._first(self.chain(c)[1 if above else 0 :], name)
        if above and got and self.lang(c.path) == "Python":  # with two bases, super() can mean a sister of the base
            if len(self.below(c)) > 150:
                return []
            for k in self.below(c):
                chain = self.chain(k)
                if c in chain and [d.id for d in self._first(chain[chain.index(c) + 1 :], name)] != [d.id for d in got]:
                    return []
        return got

    def _first(self, chain: list[Def | None], name: str) -> list[Def]:
        for t in chain:
            if t is None:
                return []
            got = self.methods([t], name)
            if (t.path, t.name, name) in self.x.hidden:
                return []
            if any(p == t.path for _, p in self.x.fields.get((t.name, name), ())) and (not got or self.lang(t.path) in ("Python", "Go")):
                return []  # a field with the name of the method
            if got:
                return got
        return []

    def _shallowest(self, c: Def, name: str) -> list[Def]:
        """Go takes the method of the embedded type that is nearest, and two at one depth are an error."""
        level: list[Def | None] = [c]
        for _ in range(6):
            got = [d for t in level if t is not None for d in self.methods([t], name)]
            if any(t is not None and (t.name, name) in self.x.fields for t in level):
                return []  # a field that holds a function
            if got:
                return got if len({d.owner for d in got}) == 1 and None not in level else []
            if None in level or any(t is not None and t.kind == "interface" for t in level):
                return []
            level = [p for t in level if t is not None for p in self.parents(t)]
        return []

    def joined(self, c: Def, name: str) -> list[Def]:
        """The method that self means in a mixin: the one that each class that joins it has."""
        if self.lang(c.path) not in MIXINS:
            return []
        found: dict[int, Def] = {}
        rows = self.below(c)
        if len(rows) > 150:
            return []
        for k in rows:
            got = self.find(k, name)
            if not got and not (self._children or {}).get(k.id):
                return []  # a class that nothing extends, and it does not have it
            found |= {d.id: d for d in got}
        return list(found.values()) if rows and len(found) == 1 else []

    def leaves(self, c: Def) -> list[Def]:
        """The classes that extend this one, and that nothing extends."""
        return [k for k in self.below(c) if not (self._children or {}).get(k.id)]

    def below(self, c: Def) -> list[Def]:
        """All classes that extend this one."""
        if c.id in self._below:
            return self._below[c.id]
        if self._children is None:
            self._children = defaultdict(list)
            for rows in self.by_name.values():
                for d in rows:
                    for p in self.parents(d):
                        if p is not None:
                            self._children[p.id].append(d)
        seen, stack, out = {c.id}, [c], []
        while stack:
            for k in self._children.get(stack.pop().id, []):
                if k.id in seen:
                    continue
                seen.add(k.id)
                stack.append(k)
                out.append(k)
        self._below[c.id] = out
        return out

    def owner(self, name: str, path: str) -> Def | None:
        rows = self.by_name.get((path, name), [])
        return rows[0] if len(rows) == 1 else None
