from __future__ import annotations

import difflib
import re


_TOKEN_RE = re.compile(r"\S+|\s+")


def word_diff_segments(original: str, revised: str) -> list[dict[str, str]]:
    """Return word-level diff segments: {'op': 'equal'|'delete'|'insert', 'text': '...'}."""
    a = _TOKEN_RE.findall(original or "")
    b = _TOKEN_RE.findall(revised or "")
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    segments: list[dict[str, str]] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            segments.append({"op": "equal", "text": "".join(a[i1:i2])})
        elif tag == "delete":
            segments.append({"op": "delete", "text": "".join(a[i1:i2])})
        elif tag == "insert":
            segments.append({"op": "insert", "text": "".join(b[j1:j2])})
        elif tag == "replace":
            segments.append({"op": "delete", "text": "".join(a[i1:i2])})
            segments.append({"op": "insert", "text": "".join(b[j1:j2])})
    return segments
