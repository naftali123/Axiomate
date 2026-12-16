"""Hebrew normalisation, tokens and prefix letters (spec 005, plan decisions 3-4).

Normalisation: niqqud and cantillation (U+0591-U+05BD, U+05BF, U+05C1-U+05C2, U+05C4-U+05C5, U+05C7) are removed. The
punctuation of that block (maqaf, paseq, sof pasuq, nun hafukha) is kept. ASCII `"` becomes `״` and `'` becomes `׳`.
Nothing else changes; final letters stay as written.

Tokens: a token is a maximal run of letters (Hebrew with its marks, or Latin) and digits. A geresh or gershayim between
two letters stays inside it, a geresh or gershayim after a letter ends it (`וכו'`), and a `.` or `,` between two digits
stays inside it. Whitespace, other punctuation, quotation marks, brackets, maqaf and hyphen separate tokens. Offsets
refer to the stored text; `norm` is the normalised token.

Prefix grammar: a word is read as (prefix, stem). The prefix is, in this order, an optional `ו`, an optional `ש` or
`כש`, an optional one of `ב`, `כ`, `ל`, `מ`, and an optional `ה` (only when no `ב`, `כ`, `ל` came before it). A prefix has
at most three letters and the stem at least two. A word on the vav list keeps its own `ו`: no prefix starts with it.
The reading with no prefix always comes first, the others by prefix length, shortest first.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_MARKS = "֑-ׇֽֿׁׂׅׄ"
_MARK_RE = re.compile(f"[{_MARKS}]")
_QUOTES = "\"'׳״"
_END_MARKS = "'׳״"
_TABLE = str.maketrans({'"': "״", "'": "׳"})


@dataclass(frozen=True)
class Token:
    start: int
    end: int
    text: str
    norm: str


def normalise(text: str) -> str:
    return _MARK_RE.sub("", text).translate(_TABLE)


def _is_mark(c: str) -> bool:
    return _MARK_RE.match(c) is not None


def _is_letter(c: str) -> bool:
    return c.isalpha() or _is_mark(c)


def _is_word_char(c: str) -> bool:
    return _is_letter(c) or c.isdigit()


def tokens(text: str) -> list[Token]:
    found: list[Token] = []
    n = len(text)
    i = 0
    while i < n:
        if not _is_word_char(text[i]):
            i += 1
            continue
        j = i + 1
        while j < n:
            c = text[j]
            if _is_word_char(c):
                j += 1
            elif c in _QUOTES and j + 1 < n and _is_letter(text[j - 1]) and _is_letter(text[j + 1]):
                j += 1
            elif c in ".," and j + 1 < n and text[j - 1].isdigit() and text[j + 1].isdigit():
                j += 1
            else:
                break
        # geresh or gershayim after a letter ends the token
        if j < n and text[j] in _END_MARKS and _is_letter(text[j - 1]):
            j += 1
        raw = text[i:j]
        found.append(Token(i, j, raw, normalise(raw)))
        i = j
    return found


_MAX_PREFIX = 3
_MIN_STEM = 2


def readings(word: str, vav_words: frozenset[str] = frozenset()) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = [("", word)]
    candidates: list[str] = []
    for vav in ("", "ו"):
        if vav and word in vav_words:
            continue
        for sh in ("", "ש", "כש"):
            for prep in ("", "ב", "כ", "ל", "מ"):
                for art in ("", "ה"):
                    if art and prep in ("ב", "כ", "ל"):
                        continue
                    prefix = vav + sh + prep + art
                    if prefix and len(prefix) <= _MAX_PREFIX:
                        candidates.append(prefix)
    for prefix in sorted(set(candidates), key=lambda p: (len(p), candidates.index(p))):
        if word.startswith(prefix) and len(word) - len(prefix) >= _MIN_STEM:
            found.append((prefix, word[len(prefix):]))
    return found
