"""The gate's checks, by what they apply to (spec 002, data model "Which checks apply where").

- An amount place with a value: `value`, `sign`, `scale`.
- A period place with a value: `period`.
- An atom: `predicate`, through the catalog's trigger terms.
- The claim: `hedge` (approximation per amount place, forward-looking wording
  per nature place, conditional wording and reported speech for the whole
  claim).

A contradiction between the text and the claim raises `Rejection`, whatever
the place's state. Missing evidence is recorded in `Findings`, unless an
assumption covers it: an assumption on an amount place excuses its scale, one
on a period place excuses the period, and one on the atom with no place
excuses the predicate. A negative value always needs something in the text
to show for it (plan decision 8).

The figure is read where it stands in its segment, so wording next to the
quote counts (parentheses, a scale word, "approximately"). The period must be
in the quote itself, or in the period place's own span; the predicate may be named anywhere in the segment.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Optional

from axiomate.claims.formula import Argument, Atom, Claim
from axiomate.gate.lexicon import approximation_before, hedges_in, predicate_evidence
from axiomate.gate.numbers import SCALE_FACTORS, Figure, find_figures
from axiomate.gate.periods import Period, find_periods
from axiomate.registry.registry import Catalog

_NEGATIVE_LABEL = re.compile(r"\bloss(?:es)?\b|\bused\s+in\b|\bdeficit\b|\bdecrease\b", re.IGNORECASE)
_EITHER_WAY_LABEL = re.compile(r"\((?:loss|losses|used\s+in|decrease|deficit)\)", re.IGNORECASE)
_DIRECTION = re.compile(
    r"\b(?P<down>decreas\w*|declin\w*|fell|dropped|reduc\w*|lower)\b|\b(?P<up>increas\w*|rose|grew|higher)\b",
    re.IGNORECASE)


class Rejection(Exception):
    def __init__(self, check: str, atom: Optional[int], place: Optional[int], message: str) -> None:
        super().__init__(message)
        self.check, self.atom, self.place, self.message = check, atom, place, message


@dataclass(frozen=True)
class Missing:
    check: str
    reason: str
    atom: Optional[int]
    place: Optional[int]
    note: str

    def flag(self) -> dict:
        data = {"reason": self.reason, "resolved": False, "atom": self.atom, "place": self.place, "note": self.note}
        return {key: item for key, item in data.items() if item is not None}


@dataclass
class Context:
    """One claim and the segment it stands in."""
    claim: Claim
    catalog: Catalog
    text: str
    start: int
    kind: str
    missing: list[Missing] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.assumed = {(a.atom, a.place) for a in self.claim.assumptions if a.atom is not None}
        self.carried = {(f.reason, f.atom, f.place) for f in self.claim.flags if not f.resolved}

    def flag(self, check: str, reason: str, atom: Optional[int], place: Optional[int], note: str) -> None:
        """Record missing evidence, unless the claim already carries that flag."""
        if (reason, atom, place) not in self.carried:
            self.missing.append(Missing(check, reason, atom, place, note))

    def region(self, argument: Argument) -> tuple[int, int]:
        """Where a place's figure must stand, in segment offsets: its own span, else the claim's."""
        start, end = argument.span or (self.claim.span_start, self.claim.span_end)
        return start - self.start, end - self.start


# --- amount ------------------------------------------------------------------------------------


def amount(ctx: Context, index: int, place: int, argument: Argument, is_change: bool) -> list[Figure]:
    """Value, sign and scale of one amount place; returns the figures that state it."""
    value = argument.value
    figures = _value(ctx, index, place, argument)
    _sign(ctx, index, place, value, figures, is_change)
    _scale(ctx, index, place, value, figures, (index, place) in ctx.assumed)
    return figures


def _value(ctx: Context, index: int, place: int, argument: Argument) -> list[Figure]:
    value = argument.value
    stated = Decimal(value["stated"])
    low, high = ctx.region(argument)
    figures = [f for f in find_figures(ctx.text) if low <= f.start and f.end <= high and f.value == stated]
    if not figures:
        raise Rejection("value", index, place, f"the text does not contain the figure {value['stated']}")
    if value["precision"] != "range" and abs(Decimal(value["low"])) != stated * SCALE_FACTORS[value["scale"]]:
        raise Rejection("value", index, place, f"{value['stated']} in {value['scale']} is not {value['low']}")
    return figures


def _direction(text: str, position: int) -> Optional[str]:
    """The last direction word before `position`: "down", "up" or None."""
    last = None
    for match in _DIRECTION.finditer(text, 0, position):
        last = "down" if match.group("down") else "up"
    return last


def _sign(ctx: Context, index: int, place: int, value: dict, figures: list[Figure], is_change: bool) -> None:
    written_negative = any(f.negative for f in figures)
    direction = _direction(ctx.text, figures[0].start) if is_change and not written_negative else None
    claimed_negative = Decimal(value["low"]) < 0
    if (written_negative or direction == "down") and not claimed_negative:
        raise Rejection("sign", index, place, "the text gives the figure as negative but the claim's value is not")
    if direction == "up" and claimed_negative:
        raise Rejection("sign", index, place, "the text gives the change as an increase but the claim's value is negative")
    if claimed_negative and not written_negative and direction != "down":
        label = ctx.text.split("\t")[0] if ctx.kind == "table_row" else ""
        if not _NEGATIVE_LABEL.search(_EITHER_WAY_LABEL.sub("", label)):
            ctx.flag("sign", "missing_background", index, place, "nothing in the text shows that the figure is negative")


def _scale(ctx: Context, index: int, place: int, value: dict, figures: list[Figure], assumed: bool) -> None:
    words = {f.scale for f in figures if f.scale}
    if words:
        if value["scale"] not in words:
            raise Rejection("scale", index, place,
                            f"the text says {', '.join(sorted(words))}, the claim says {value['scale']}")
        return
    if assumed:
        return
    self_evident = value["scale"] == "units" and (
        ctx.kind != "table_row" or value["unit"] in ("currency_per_share", "percent"))
    if not self_evident:
        ctx.flag("scale", "missing_background", index, place, "the scale is not in the text and no assumption records it")


# --- period ------------------------------------------------------------------------------------


def _matches(found: Period, value: dict) -> bool:
    if found.end is not None:
        return (found.start, found.end) == (value["start"], value["end"])
    return (found.fiscal_year, found.fiscal_period) == (value["fiscal_year"], value["fiscal_period"])


def period(ctx: Context, index: int, place: int, argument: Argument) -> None:
    """A period place agrees with a period stated where it is read, or rests on an assumption.

    It is read in its own span when it has one (a quote may state the periods
    of several atoms, or refer to a baseline with a relative phrase), else in
    the quote. A stated period that differs from the place contradicts it.
    """
    if argument.span is None:
        text = ctx.claim.quote
    else:
        text = ctx.text[argument.span[0] - ctx.start:argument.span[1] - ctx.start]
    stated = find_periods(text)
    if any(_matches(found, argument.value) for found in stated):
        return
    if stated:
        raise Rejection("period", index, place, "the text states a different period from the claim's")
    if (index, place) not in ctx.assumed:
        ctx.flag("period", "underspecified_time", index, place,
                 "the period is not in the text and no assumption records it")


# --- predicate ---------------------------------------------------------------------------------


def predicate(ctx: Context, index: int, atom: Atom) -> None:
    name = atom.predicate
    if not ctx.catalog.predicates[name].triggers:
        ctx.flag("predicate", "unmapped_metric", index, None, f"{name} names no metric of the catalog")
        return
    evidence = {predicate_evidence(ctx.claim.quote, name, ctx.catalog), predicate_evidence(ctx.text, name, ctx.catalog)}
    if "term" in evidence:
        return
    if "component" in evidence:
        ctx.flag("predicate", "unmapped_metric", index, None, f"the text names a component of {name}, not {name}")
        return
    if (index, None) in ctx.assumed:
        return
    others = [other for other, entry in ctx.catalog.predicates.items()
              if other != name and entry.triggers and predicate_evidence(ctx.text, other, ctx.catalog) == "term"]
    if others:
        raise Rejection("predicate", index, None, f"the text names {', '.join(others)}, not {name}")
    ctx.flag("predicate", "unmapped_metric", index, None, f"{name} is not named in the text and no assumption records it")


# --- hedge -------------------------------------------------------------------------------------


def hedge(ctx: Context, figures: dict[tuple[int, int], list[Figure]], natures: list[tuple[int, int, str]]) -> None:
    for (index, place), found in figures.items():
        value = ctx.claim.atoms[index].arguments[place].value
        if value["precision"] == "exact" and any(approximation_before(ctx.text, f.start) for f in found):
            ctx.flag("hedge", "hedged_or_conditional", index, place, "the text gives the figure as approximate")
    kinds = hedges_in(ctx.claim.quote)
    if "forward" in kinds:
        for index, place, nature in natures:
            if nature == "actual":
                ctx.flag("hedge", "hedged_or_conditional", index, place,
                         "the quote is forward-looking but the claim states an actual result")
    reasons = {f.reason for f in ctx.claim.flags}
    if "conditional" in kinds and "hedged_or_conditional" not in reasons:
        ctx.flag("hedge", "hedged_or_conditional", None, None, "the quote is conditional")
    if "reported" in kinds and "reported_speech" not in reasons:
        ctx.flag("hedge", "reported_speech", None, None, "the quote reports what others say")
