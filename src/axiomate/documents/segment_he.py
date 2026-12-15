"""Deterministic Hebrew segmentation (spec 005, plan decision 2).

The result is a pure function of the text and the format. Any change that alters the output for an existing document
must raise SEGMENTER_VERSION.

Blocks and kinds are those of `segment.py` (spec 001): a blank line ends a block, table rows and headings are
recognised the same way. Plain text is the only format ingested for Hebrew.

Sentences (inside a prose block)
A sentence ends at `.`, `!` or `?` (a run of them, such as `?!`) followed by whitespace. Hebrew has no capital
letters, so none is required. The mark does not end a sentence:
- inside a number (no whitespace follows it);
- after a listed abbreviation that ends in geresh or gershayim, in the Hebrew (׳ ״) or ASCII (' ") form;
- after letters separated by full stops (`מ.ק.`, `ת.ז.`) or a single letter standing alone;
- inside quotation marks or brackets, or after a quotation mark that never closes (the rest of the block then stays
  one sentence).
Quotation marks are “ ” „ « » and ASCII `"`. An ASCII `"` between two letters is gershayim, not a quotation mark; an
ASCII `'` is never a quotation mark. A quotation `"` opens when it follows the start, whitespace or an opening
bracket or dash, and closes otherwise. Brackets ( ) [ ] also count as depth. Niqqud and cantillation (U+0591-U+05C7)
count as letters. When in doubt the rules do not split.
"""
from __future__ import annotations

import re

from axiomate.documents.segment import Segment, segment_with

SEGMENTER_VERSION = "1"

ABBREVIATIONS = frozenset({
    "וכו'", "מס'", "עמ'", 'ד"ר', "פרופ'", "גב'", "רח'", "וכד'", 'בע"מ', 'ע"י', "וגו'", "מק'", 'נ"ב', 'כ"ת', 'ת"ד',
    'ע"פ', "סע'", "פס'", "מ'", "ס'",
})

_MARK_RUN = re.compile(r"[.!?]+")
_DOTTED = re.compile(r"(?:[^\W\d_]\.)*[^\W\d_]")
_OPEN = "“„«"
_CLOSE = "”»"
_BRACKETS = {"(": 1, "[": 1, ")": -1, "]": -1}
_OPENING_CONTEXT = "([{-–—־"


def _is_letter(char: str) -> bool:
    return char.isalpha() or "֑" <= char <= "ׇ"


def segment(text: str, fmt: str) -> list[Segment]:
    """Split canonical Hebrew text into ordered, non-overlapping segments."""
    return segment_with(text, fmt, _cuts)


def _cuts(block: str) -> list[int]:
    """End offsets of the sentences in a prose block."""
    cuts = []
    depth = 0
    position = 0
    while position < len(block):
        char = block[position]
        if char in _OPEN or char in _BRACKETS and _BRACKETS[char] > 0:
            depth += 1
        elif char in _CLOSE or char in _BRACKETS:
            depth = max(depth - 1, 0)
        elif char == '"':
            depth = _toggle_ascii_quote(block, position, depth)
        elif char in ".!?":
            end = _MARK_RUN.match(block, position).end()
            if depth == 0 and _ends_sentence(block, position, end):
                cuts.append(end)
            position = end
            continue
        position += 1
    return cuts


def _toggle_ascii_quote(block: str, position: int, depth: int) -> int:
    before = block[position - 1] if position else ""
    after = block[position + 1] if position + 1 < len(block) else ""
    if _is_letter(before) and _is_letter(after):
        return depth
    opening = not before or before.isspace() or before in _OPENING_CONTEXT
    return depth + 1 if opening else max(depth - 1, 0)


def _ends_sentence(block: str, start: int, end: int) -> bool:
    if end >= len(block) or not block[end].isspace():
        return False
    words = block[:start].split()
    if not words or block[start - 1].isspace():
        return True
    word = words[-1].lstrip("([“„«\"").replace("׳", "'").replace("״", '"')
    if block[start] == "." and _DOTTED.fullmatch(word):
        return False
    return word not in ABBREVIATIONS
