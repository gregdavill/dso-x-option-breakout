# SPDX-FileCopyrightText: 2026 Greg Davill
# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Minimal KiCad s-expression reader/writer that keeps quoting."""
import re


class Q(str):
    """A quoted string token."""


def parse(s):
    stack = [[]]
    for m in re.finditer(r'"((?:[^"\\]|\\.)*)"|([()])|([^\s()"]+)', s):
        if m[2] == "(":
            stack.append([])
        elif m[2] == ")":
            x = stack.pop()
            stack[-1].append(x)
        else:
            stack[-1].append(Q(m[1]) if m[1] is not None else m[3])
    return stack[0][0]


def dump(n, ind=0):
    if isinstance(n, Q):
        return '"%s"' % n
    if isinstance(n, float):
        return ("%.4f" % n).rstrip("0").rstrip(".")
    if not isinstance(n, list):
        return str(n)
    if any(isinstance(x, list) for x in n):
        out = "("
        for i, x in enumerate(n):
            out += ("\n" + "\t" * (ind + 1) if isinstance(x, list) else " " if i else "") + dump(x, ind + 1)
        return out + "\n" + "\t" * ind + ")"
    return "(" + " ".join(dump(x) for x in n) + ")"


def kids(n, k):
    return [x for x in n if isinstance(x, list) and x and x[0] == k]


def kid(n, k):
    r = kids(n, k)
    return r[0] if r else None
