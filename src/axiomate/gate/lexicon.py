"""Reading the text for a predicate and for hedges.

`predicate_evidence` says whether a text names a financial predicate:
- "term": the predicate itself is named ("total revenues", "net income");
- "component": only a part of it is named ("rental revenue", "Games revenues");
- None: nothing relevant.

The terms are the predicate's English trigger forms in the catalog (spec 001,
`registry/catalog.json`), matched case-insensitively as whole words, with any
run of whitespace between words. This module keeps only what is not a term:
- Revenue: the word before the term decides. An ordinary word ("total",
  "net", "our", "the", "in", "of" ...) or nothing gives a term; any other word
  names a part. "X total revenues" with a capitalized X also names a part.
- Net income: wording that turns it into a per-share figure before any number
  is not net income.
- Hedging words: approximation, forward-looking, conditional, reported speech.
"""
from __future__ import annotations

import re
from functools import cache
from typing import Optional

from axiomate.registry.registry import Catalog, load_catalog

_PLAIN_BEFORE_REVENUE = frozenset({
    "total", "net", "consolidated", "our", "the", "in", "of", "and", "its", "their", "quarterly", "annual", "had",
    "with", "to", "for", "on", "that", "as", "while", "aggregate", "overall", "reflected",
})
_WORD = re.compile(r"[A-Za-z][A-Za-z'’\-]*")


_APPROXIMATION = frozenset({"approximately", "about", "roughly", "nearly", "almost", "around", "approx", "approx.", "~"})
_FORWARD = re.compile(
    r"\b(?:expects?|expected|anticipates?|anticipated|guidance|forecasts?|forecasted|outlook|projects|projected|"
    r"targets?|will)\b", re.IGNORECASE)
_CONDITIONAL = re.compile(r"\b(?:may|might|could|if|unless|should)\b|\b[Ss]ubject\s+to\b")
_REPORTED = re.compile(r"\baccording\s+to\b|\breportedly\b|\banalysts?\b", re.IGNORECASE)


def _terms(catalog: Catalog, predicate: str) -> Optional[re.Pattern]:
    """One pattern for the trigger forms of a predicate; None when it has none."""
    return _pattern(tuple(t.form for t in catalog.predicates[predicate].triggers))


@cache
def _pattern(forms: tuple[str, ...]) -> Optional[re.Pattern]:
    if not forms:
        return None
    longest_first = sorted(forms, key=len, reverse=True)
    alternatives = (r"\s+".join(re.escape(word) for word in form.split()) for form in longest_first)
    return re.compile(r"(?<![A-Za-z])(?:" + "|".join(alternatives) + r")(?![A-Za-z])", re.IGNORECASE)


def _revenue_evidence(text: str, terms: re.Pattern) -> Optional[str]:
    best = None
    for match in terms.finditer(text):
        words = _WORD.findall(text[:match.start()].split("\t")[-1])
        before = words[-1] if words else ""
        if before.lower() == "total" and len(words) > 1 and words[-2][0].isupper() and words[-2].lower() not in _PLAIN_BEFORE_REVENUE:
            best = best or "component"
        elif before == "" or before.lower() in _PLAIN_BEFORE_REVENUE:
            return "term"
        else:
            best = best or "component"
    return best


def _net_income_evidence(text: str, terms: re.Pattern, per_share: Optional[re.Pattern]) -> Optional[str]:
    for match in terms.finditer(text):
        until_number = re.split(r"\d", text[match.end():], maxsplit=1)[0]
        if per_share is None or not per_share.search(until_number):
            return "term"
    return None


def predicate_evidence(text: str, predicate: str, catalog: Optional[Catalog] = None) -> Optional[str]:
    """Whether `text` names `predicate`: "term", "component" or None."""
    catalog = catalog or load_catalog()
    if predicate not in catalog.predicates:
        raise ValueError(f"unknown predicate: {predicate}")
    terms = _terms(catalog, predicate)
    if terms is None:
        return None
    text = " ".join(text.replace("\t", " \t ").split(" "))
    if predicate == "revenue":
        return _revenue_evidence(text, terms)
    if predicate == "net_income":
        return _net_income_evidence(text, terms, _terms(catalog, "earnings_per_share"))
    return "term" if terms.search(text) else None


def approximation_before(text: str, position: int) -> bool:
    """Whether an approximation word stands directly before the figure at `position`."""
    words = text[:position].replace("$", " ").replace("(", " ").split()
    return bool(words) and words[-1].lower() in _APPROXIMATION


def hedges_in(text: str) -> set[str]:
    """Kinds of hedging wording in `text`: "forward", "conditional", "reported"."""
    kinds = set()
    if _FORWARD.search(text):
        kinds.add("forward")
    if _CONDITIONAL.search(text):
        kinds.add("conditional")
    if _REPORTED.search(text):
        kinds.add("reported")
    return kinds
