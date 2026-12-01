"""A guard for the regexes of project profiles, which run on every line of every document: a quantified group that itself holds a
quantifier or an alternative (`(a+)+`, `(a*)*`, `(a|aa)*`) can backtrack exponentially, so such a pattern is refused. The check reads
the pattern text only (escapes and character classes skipped); it is a heuristic that refuses some harmless patterns, never one a
profile needs."""
import re

QUANTIFIERS = "*+?"
REPEATERS = ("*", "+")
BOUNDED = re.compile(r"\{\d*(?:,\d*)?\}")
CLASS_OPEN, CLASS_CLOSE, CLASS_NEGATION = "[", "]", "^"
GROUP_OPEN, GROUP_CLOSE = "(", ")"
ALTERNATIVE = "|"
ESCAPE = "\\"


def _class_end(pattern, start):
    """The position after the character class that opens at `start`."""
    position = start + 1
    if position < len(pattern) and pattern[position] == CLASS_NEGATION:
        position += 1
    if position < len(pattern) and pattern[position] == CLASS_CLOSE:  # a leading `]` is a member
        position += 1
    while position < len(pattern) and pattern[position] != CLASS_CLOSE:
        position += 2 if pattern[position] == ESCAPE else 1
    return position + 1


def has_nested_quantifier(pattern):
    """Whether a group that is repeated without a bound (`*`, `+`, `{n,}` or `{n,m}`) holds a quantifier or an alternative."""
    holds = []  # per open group: whether it holds a quantifier or an alternative
    position = 0
    while position < len(pattern):
        mark = pattern[position]
        if mark == ESCAPE:
            position += 2
        elif mark == CLASS_OPEN:
            position = _class_end(pattern, position)
        elif mark == GROUP_OPEN:
            holds.append(False)
            position += 2 if pattern.startswith("?", position + 1) else 1  # `(?` is no quantifier
        elif mark == GROUP_CLOSE:
            inner = holds.pop() if holds else False
            position += 1
            following = BOUNDED.match(pattern, position)
            repeated = following is not None or pattern[position:position + 1] in REPEATERS
            if repeated and inner:
                return True
            if holds and (inner or repeated):
                holds[-1] = True
        else:
            if holds and (mark in QUANTIFIERS or mark == ALTERNATIVE or BOUNDED.match(pattern, position)):
                holds[-1] = True
            position += 1
    return False
