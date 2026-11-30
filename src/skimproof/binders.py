"""Names that the text of a function binds, in any way: variables, patterns, closures, loops, and catches.

A name that is bound more than one time, or in a way that the walk does not follow, has no known type. A name too many only loses a proof.
"""

from __future__ import annotations

import re
from collections import Counter

_NOT_A_TYPE = set("return await new throw else in is as out ref yield not and or when goto case delete typeof sizeof co_return co_await co_yield package import using if while do try assert extends implements instanceof default break continue".split())
# A type and a name: Other s, out Other s, catch (Err s), case Other s, for (Other s : list), std::vector<int>& s
_DECL = re.compile(r"(?<![\w.>])([A-Za-z_][\w.:]{0,80}(?:<[^<>;(){}]{0,80}(?:<[^<>;(){}]{0,60}>[^<>;(){}]{0,40})?>)?(?:\[[,\s]{0,8}\]){0,3}[?*&]{0,3})[ \t\n*&]{1,24}([A-Za-z_]\w*)[ \t\n]{0,24}(?=[=;,)\]:{\[(]|in\b|=>|when\b|->)")
_ARROW = re.compile(r"(?<![\w.$])([A-Za-z_$][\w$]*)\s{0,9}(?:=>|->)")
_ARROWS = re.compile(r"\(([^()]{0,200})\)\s{0,9}(?:=>|->)")
_TUPLE = re.compile(r"\(([^()=]{1,200})\)\s{0,9}=(?![=>])")
_IDS = re.compile(r"[A-Za-z_$][\w$]*")

_RULES: dict[str, tuple[re.Pattern, ...]] = {
    "Kotlin": tuple(map(re.compile, (r"\b(?:val|var|fun)\s+([A-Za-z_]\w*)", r"\b(?:val|var)\s*\(([^()]{0,200})\)", r"\bfor\s*\(\s*\(?([\w\s,:<>?]{1,120}?)\)?\s+in\b", r"\bcatch\s*\(\s*(\w+)", r"\{\s*\(?([\w\s,:<>?.()]{1,160}?)\)?\s*->"))),
    "Swift": tuple(map(re.compile, (r"\b(?:let|var|func)\s+([A-Za-z_]\w*)", r"\b(?:let|var)\s*\(([^()]{0,200})\)", r"\bfor\s+(?:case\s+)?(?:let\s+|var\s+)?\(?([\w\s,]{1,120}?)\)?\s+in\b", r"\{\s*(?:\[[^\]\n]{0,80}\]\s*)?\(?([\w\s,:.<>?\[\]@]{1,160}?)\)?\s*(?:async\s*)?(?:throws\s*)?(?:->\s*[\w.<>?\[\]]{1,60}\s*)?\bin\b", r"\bcase\s+(?:let\s+|var\s+)?\.?\w{0,60}\(([^()]{0,160})\)", r"\b(?:let|var)\s+[A-Za-z_]\w*\s*(?:=[^,{}\n]{0,80})?,\s*(?:let\s+|var\s+)?([A-Za-z_]\w*)\s*[=:]"))),
    "Scala": tuple(map(re.compile, (r"\b(?:val|var|def)\s+([A-Za-z_]\w*)", r"\b(?:val|var)\s*\w{0,40}\(([^()]{0,200})\)", r"(?<![\w.])([a-z_]\w*)\s*(?::\s*[\w.\[\]]{1,80})?\s*=>", r"\(([^()]{0,200})\)\s*=>", r"\bcase\s+([^=\n]{1,200}?)(?:=>|\bif\b)", r"(?<![\w.])([a-z_]\w*)\s*<-", r"\(([^()]{0,200})\)\s*<-"))),
    "Ruby": tuple(map(re.compile, (r"\|([^|\n]{1,160})\|", r"(?<![\w.@$:])([a-z_]\w*)\s*(?:\|\||&&|[+-])?=(?![=~>])", r"\brescue\b[^\n]{0,120}=>\s*([a-z_]\w*)", r"\bfor\s+([a-z_][\w, ]{0,80}?)\s+in\b", r"(?<![\w.@$])([a-z_]\w{0,40}(?:\s{0,4},\s{0,4}\*?[a-z_]\w{0,40}){1,6})\s{0,4}=(?![=~>])", r"\bin\s+([^\n]{1,120})\bthen\b", r"=>\s*([a-z_]\w*)\s*$"))),
    "PHP": tuple(map(re.compile, (r"(\$\w+)\s*(?:\?\?)?=(?![=>])", r"\bas\s+(?:\$\w+\s*=>\s*)?&?(\$\w+)", r"\bas\s+(\$\w+)\s*=>", r"(?:\blist\s*\(|\[)([^\[\]();]{0,200})[\])]\s*=(?![=>])", r"\bcatch\s*\([^)$]{0,120}(\$\w+)", r"\b(?:global|static)\s+([^;]{1,120});", r"\bas\s+(?:\[|list\s*\()([^\])]{0,160})", r"&(\$\w+)"))),
    "Zig": tuple(map(re.compile, (r"\|([^|\n]{1,80})\|", r"\b(?:const|var)\s+(\w+)"))),
    "C": (_DECL, *map(re.compile, (r"\bauto\s*(?:const\s*)?&{0,2}\s*\[([^\]\n]{1,120})\]", r"[\[,]\s*&?([A-Za-z_]\w*)\s*=(?!=)", r"\(\s*[*&^]\s*(?:const\s+)?([A-Za-z_]\w*)\s*(?:\[[^\]]{0,20}\])?\)\s*[\(\[]", r",\s*[*&]?\s*([A-Za-z_]\w*)\s*(?==[^=])"))),
    "C#": (_DECL, _ARROW, _ARROWS, _TUPLE, *map(re.compile, (r"\bvar\s*\(([^()]{0,200})\)", r"\b(?:from|let|into|join)\s+([A-Za-z_]\w*)", r"\bdelegate\s*\(([^()]{0,200})\)"))),
    "Java": (_DECL, _ARROW, _ARROWS),
}
_WORDS = set("let var val case in for if is as where true false nil null none some fun func def new this self return and or not when then do else of mut const final".split())


def bound(lang: str, text: str) -> Counter:
    """How many times each name is bound in this text."""
    if lang not in _RULES or len(text) > 400_000:
        return Counter()
    seen: set[tuple[str, int]] = set()  # two rules can find one name
    for rule in _RULES[lang]:
        for m in rule.finditer(text):
            if rule is _DECL:
                head = re.split(r"[<\[?*&]", m[1])[0].strip()
                if head not in _NOT_A_TYPE and m[2] not in _NOT_A_TYPE:
                    seen.add((m[2], m.start(2)))
            elif lang == "PHP":
                seen |= {(k[0], m.start(1) + k.start()) for k in re.finditer(r"\$\w+", m[1])}
            else:
                # In "a: A, b: B" the names are before the colons. In "A a, B b" they are the last words. In a pattern they can be anywhere.
                for part in re.finditer(r"[^,]+", m[1]):
                    ids = [k for k in _IDS.finditer(part[0].split(":")[0]) if k[0] not in _WORDS]
                    seen |= {(k[0], m.start(1) + part.start() + k.start()) for k in (ids if "case" in rule.pattern or r"\bin\s+(" in rule.pattern else ids[-1:])}
    return Counter(n for n, _ in seen)
