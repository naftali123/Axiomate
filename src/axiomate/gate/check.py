"""The validation gate: deterministic checks between a candidate claim and its quote (spec 002).

Every candidate gets exactly one outcome:
- `rejected`: the text contradicts the claim. Nothing is stored.
- `flagged`: the text is silent on something the claim asserts and no
  assumption covers it, or the claim already carries an unresolved flag. The
  claim is stored as not formalizable.
- `passed`: neither.

The checks run in a fixed order (plan decision 1): the quote; then, atom by
atom, each place in place order with the checks of its type (amount: value,
sign, scale; period: period) and the atom's predicate; then hedging. The first
contradiction decides a rejection. Missing evidence is collected, so a flagged
claim carries every flag that applies; `check`, `atom_index` and `place` name
the first one.

The claim rules of spec 001 (schema, catalog, argument states) come first and
are errors, not outcomes: the gate checks claims, it does not repair them.
"""
from __future__ import annotations

import dataclasses
import sqlite3
from dataclasses import dataclass
from typing import Any, Optional

from axiomate.claims import formula
from axiomate.claims.formula import Claim
from axiomate.claims.submit import _ground, check_spans
from axiomate.errors import AxiomateError
from axiomate.gate import checks
from axiomate.registry.registry import Catalog, load_catalog


@dataclass(frozen=True)
class GateResult:
    outcome: str
    check: Optional[str] = None
    atom_index: Optional[int] = None
    place: Optional[int] = None
    message: Optional[str] = None
    flags: list[dict[str, Any]] = dataclasses.field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"outcome": self.outcome, "check": self.check, "atom_index": self.atom_index, "place": self.place,
                "message": self.message, "flags": self.flags}


def check(conn: sqlite3.Connection, data: Any, *, catalog: Optional[Catalog] = None) -> GateResult:
    """Run the gate on one submitted claim. Stores nothing.

    A claim that breaks the claim rules, or names an unknown document, raises
    AxiomateError; a quote that is not at its address is a rejection by the
    `quote` check.
    """
    catalog = catalog or load_catalog()
    claim = formula.parse_claim(data)
    if claim.catalog_version is not None and claim.catalog_version != catalog.version:
        raise AxiomateError("schema_invalid", f"the current catalog is version {catalog.version}", "catalog_version")
    claim = formula.check_states(formula.check_catalog(claim, catalog), catalog)
    try:
        index = _ground(conn, claim)
        check_spans(conn, claim, index)
    except AxiomateError as error:
        if error.code == "document_not_found":
            raise
        return GateResult("rejected", "quote", message=error.message)
    row = conn.execute(
        "SELECT s.start, s.kind, substr(d.canonical_text, s.start + 1, s.end - s.start) AS text"
        " FROM segment s JOIN document d ON d.id = s.document_id WHERE s.document_id = ? AND s.idx = ?",
        (claim.document_id, index)).fetchone()
    return check_claim(claim, catalog, segment_text=row["text"], segment_start=row["start"], segment_kind=row["kind"])


def check_claim(claim: Claim, catalog: Catalog, *, segment_text: str, segment_start: int,
                segment_kind: str) -> GateResult:
    """Run the checks on a claim that meets the claim rules and whose quote is known to be in its segment."""
    ctx = checks.Context(claim, catalog, segment_text, segment_start, segment_kind)
    figures: dict[tuple[int, int], list] = {}
    natures: list[tuple[int, int, str]] = []
    try:
        for index, atom in enumerate(claim.atoms):
            places = catalog.predicates[atom.predicate].places
            change = any(places[n].role == "baseline" and a.state in ("given", "assumed")
                         for n, a in atom.arguments.items())
            for number in sorted(atom.arguments):
                argument = atom.arguments[number]
                if argument.state not in ("given", "assumed"):
                    continue
                kind = places[number].type
                if kind == "amount":
                    figures[(index, number)] = checks.amount(ctx, index, number, argument, change)
                elif kind == "period":
                    checks.period(ctx, index, number, argument)
                elif places[number].role == "nature":
                    natures.append((index, number, argument.value))
            checks.predicate(ctx, index, atom)
        checks.hedge(ctx, figures, natures)
    except checks.Rejection as rejection:
        return GateResult("rejected", rejection.check, rejection.atom, rejection.place, rejection.message)
    if ctx.missing:
        first = ctx.missing[0]
        return GateResult("flagged", first.check, first.atom, first.place, first.note,
                          [missing.flag() for missing in ctx.missing])
    if any(not flag.resolved for flag in claim.flags):
        return GateResult("flagged", message="the claim carries an unresolved flag")
    return GateResult("passed")
