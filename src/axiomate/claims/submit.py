"""Claim submission: the only way a claim enters the store.

A claim is stored only if it passes, in this order (data model, order of checks):
1. the shape (`formula.parse_claim`) and a given catalog version equal to the catalog's;
2. the catalog (predicates, places, values) and the argument states;
3. the status check: a submitted status must equal the derived one;
4. grounding: the document exists, `said_on` is the document's publication date, the claim span lies
   inside one segment, the stored text between the offsets equals the quote, and every other span
   (cues, triggers, argument spans, span values) lies inside that segment.

Identity and versions. A claim's id is the SHA-256 of `document_id:span_start:span_end:predicates`, the
predicates being the sorted, comma-joined ids in the tree, at first submission. Submitting the same
content again returns the stored claim. Different content for an existing id is refused unless it is
sent as a correction (`supersedes`), which adds the next version under the same id.
"""
from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass, replace
from typing import Any, Optional

from axiomate.claims import formula
from axiomate.claims.formula import Claim, Node
from axiomate.claims.query import load_canonical
from axiomate.claims.status import derive_status
from axiomate.claims.values import canonical_json
from axiomate.errors import AxiomateError
from axiomate.registry.registry import Catalog, load_catalog
from axiomate.store import db


@dataclass(frozen=True)
class SubmitResult:
    claim_id: str
    version: int
    status: str
    created: bool


def claim_id_for(claim: Claim) -> str:
    key = f"{claim.document_id}:{claim.span_start}:{claim.span_end}:{','.join(formula.predicates(claim))}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _ground(conn: sqlite3.Connection, claim: Claim) -> int:
    """Check the claim against its source document; return the segment index."""
    document = conn.execute(
        "SELECT published_on, canonical_text FROM document WHERE id = ?", (claim.document_id,)).fetchone()
    if document is None:
        raise AxiomateError("document_not_found", f"no document with id {claim.document_id}", "document_id")
    if claim.said_on != document["published_on"]:
        raise AxiomateError(
            "said_on_mismatch", f"said_on must be the document's publication date, {document['published_on']}", "said_on")
    if claim.segment_index is None:
        row = conn.execute(
            "SELECT idx FROM segment WHERE document_id = ? AND start <= ? AND end > ? ORDER BY idx LIMIT 1",
            (claim.document_id, claim.span_start, claim.span_start)).fetchone()
        if row is None:
            raise AxiomateError("span_outside_segment", "span_start does not lie inside any segment", "span_start")
        index, named = row["idx"], False
    else:
        index, named = claim.segment_index, True
    segment = conn.execute(
        "SELECT start, end FROM segment WHERE document_id = ? AND idx = ?", (claim.document_id, index)).fetchone()
    if segment is None:
        raise AxiomateError("span_outside_segment", f"the document has no segment {index}", "segment_index")
    if claim.span_start < segment["start"] or claim.span_start >= segment["end"]:
        raise AxiomateError(
            "span_outside_segment", f"the span does not start inside segment {index}",
            "segment_index" if named else "span_start")
    if claim.span_end > segment["end"]:
        raise AxiomateError("span_outside_segment", f"the span runs past the end of segment {index}", "span_end")
    if document["canonical_text"][claim.span_start:claim.span_end] != claim.quote:
        raise AxiomateError("span_mismatch", "the stored text at the span is not the quote", "quote")
    return index


def _outside(span: tuple[int, int], segment: Any) -> bool:
    return span[0] < segment["start"] or span[1] > segment["end"]


def _other_spans(claim: Claim):
    """Every span besides the claim's own, with the field naming it, in the order they are checked."""
    def cues(node, where):
        if isinstance(node, Node):
            if node.cue is not None:
                yield f"{where}.cue", node.cue
            for i, arg in enumerate(node.args):
                yield from cues(arg, f"{where}.args[{i}]")
    yield from cues(claim.tree, "tree")
    for i, atom in enumerate(claim.atoms):
        if atom.trigger is not None:
            yield f"atoms[{i}].trigger", atom.trigger
        for number in sorted(atom.arguments):
            argument = atom.arguments[number]
            where = f"atoms[{i}].arguments.{number}"
            if argument.span is not None:
                yield f"{where}.span", argument.span
            if isinstance(argument.value, dict) and "span" in argument.value:
                yield f"{where}.value", tuple(argument.value["span"])


def check_spans(conn: sqlite3.Connection, claim: Claim, segment_index: int) -> None:
    """Every span of the claim other than its own lies inside the claim's segment."""
    segment = conn.execute(
        "SELECT start, end FROM segment WHERE document_id = ? AND idx = ?", (claim.document_id, segment_index)).fetchone()
    for field, span in _other_spans(claim):
        if _outside(span, segment):
            raise AxiomateError("span_outside_segment", f"the span does not lie inside segment {segment_index}", field)


def _insert(conn: sqlite3.Connection, claim: Claim, claim_id: str, version: int) -> None:
    conn.execute(
        "INSERT INTO claim (id, version, catalog_version, document_id, segment_index, span_start, span_end, quote,"
        " said_on, tree, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (claim_id, version, claim.catalog_version, claim.document_id, claim.segment_index, claim.span_start,
         claim.span_end, claim.quote, claim.said_on, canonical_json(formula._tree_data(claim.tree)), claim.status))
    for i, atom in enumerate(claim.atoms):
        trigger = atom.trigger or (None, None)
        conn.execute(
            "INSERT INTO atom (claim_id, claim_version, idx, predicate, trigger_start, trigger_end, tense)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)", (claim_id, version, i, atom.predicate, *trigger, atom.tense))
        for number, argument in sorted(atom.arguments.items()):
            span = argument.span or (None, None)
            conn.execute(
                "INSERT INTO argument (claim_id, claim_version, atom_index, place, state, value, span_start, span_end)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (claim_id, version, i, number, argument.state,
                 None if argument.value is None else canonical_json(argument.value), *span))
    conn.executemany(
        "INSERT INTO flag (claim_id, claim_version, seq, reason, atom_index, place, resolved, note)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [(claim_id, version, seq, f.reason, f.atom, f.place, int(f.resolved), f.note)
         for seq, f in enumerate(claim.flags)])
    conn.executemany(
        "INSERT INTO assumption (claim_id, claim_version, seq, statement, atom_index, place, origin)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(claim_id, version, seq, a.statement, a.atom, a.place, a.origin) for seq, a in enumerate(claim.assumptions)])


def submit(conn: sqlite3.Connection, data: Any, *, supersedes: Optional[str] = None,
           catalog: Optional[Catalog] = None) -> SubmitResult:
    """Validate, ground and store one claim, or raise AxiomateError and store nothing."""
    catalog = catalog or load_catalog()
    claim = formula.parse_claim(data)
    if claim.catalog_version is not None and claim.catalog_version != catalog.version:
        raise AxiomateError(
            "schema_invalid", f"catalog_version must be the current catalog's, {catalog.version}", "catalog_version")
    claim = formula.check_states(formula.check_catalog(claim, catalog), catalog)
    status = derive_status(claim.flags, claim.assumptions)
    if claim.status is not None and claim.status != status:
        raise AxiomateError(
            "status_mismatch", f"the status follows from the flags and assumptions and is {status}", "status")

    with db.transaction(conn):
        segment_index = _ground(conn, claim)
        check_spans(conn, claim, segment_index)
        claim = replace(claim, status=status, segment_index=segment_index, catalog_version=catalog.version)
        claim_id = supersedes or claim_id_for(claim)
        latest = conn.execute("SELECT max(version) FROM claim WHERE id = ?", (claim_id,)).fetchone()[0]
        if supersedes is not None and latest is None:
            raise AxiomateError("not_found", f"no claim with id {supersedes} to correct", "supersedes")
        if latest is not None:
            if load_canonical(conn, claim_id, latest) == formula.canonical(claim):
                return SubmitResult(claim_id, latest, status, created=False)
            if supersedes is None:
                raise AxiomateError(
                    "claim_exists",
                    f"a different claim is already stored for this span and predicates; to correct it, supersede {claim_id}",
                    None)
        version = (latest or 0) + 1
        _insert(conn, claim, claim_id, version)
    return SubmitResult(claim_id, version, status, created=True)
