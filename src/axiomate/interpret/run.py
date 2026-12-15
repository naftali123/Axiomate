"""One interpretation pass over a stored filing.

For every selected segment the stored reply is read, or requested from the
model when a client is given. Each candidate in a reply is one atom of a
financial predicate; code builds the claim of spec 001 from it (locating its
quote and any quoted label in the segment, filling the publisher as the
company, turning assumptions into assumed places) and the claim then goes
through the claim rules, the validation gate and the claim store, in that
order. Every candidate ends with exactly one recorded outcome. Nothing a model
returns is stored as a claim without passing the gate.

A run is identified by producer, document, instruction version, model, catalog
version and the gate's rules version. Running it again returns the recorded
result and changes nothing. Runs and outcomes are written through
`store.runs` only.

A reply that fails on its own (`reply_failed`) is counted and the run goes on.
Any other error from the client stops the run before anything is recorded;
replies already paid for stay in the reply store.
"""
from __future__ import annotations

import re
import sqlite3
from typing import Any, Callable, Optional

from pydantic import BaseModel, ValidationError

from axiomate import gate
from axiomate.claims.submit import submit
from axiomate.claims.values import canonical_json
from axiomate.documents.segment import Segment
from axiomate.errors import AxiomateError
from axiomate.gate.check import check as gate_check
from axiomate.interpret.prompt import INSTRUCTION_VERSION, MODEL
from axiomate.interpret.replies import ReplyStore, reply_key
from axiomate.interpret.reply import Candidate, Reply
from axiomate.interpret.select import request_text, select
from axiomate.registry.registry import Catalog, load_catalog
from axiomate.store import db, runs

Client = Callable[[str], dict[str, Any]]
Decision = tuple[str, Optional[str], Optional[int], Optional[int], Optional[str]]
_FIELD = re.compile(r"atoms\[(\d+)\](?:\.arguments\.(\d+))?")


def _rejected(check: str, atom: Optional[int] = None, place: Optional[int] = None) -> Decision:
    return "rejected", check, atom, place, None


def _error_decision(error: AxiomateError) -> Decision:
    """A claim-rule error as a rejection: schema for a malformed claim, catalog for any other rule."""
    found = _FIELD.match(error.field or "")
    atom = int(found.group(1)) if found else None
    place = int(found.group(2)) if found and found.group(2) else None
    return _rejected("schema" if error.code == "schema_invalid" else "catalog", atom, place)


def _locate(body: str, quote: str, occurrence: int) -> Optional[int]:
    position = -1
    for _ in range(max(occurrence, 1)):
        position = body.find(quote, position + 1)
        if position < 0:
            return None
    return position


def _build(candidate: Candidate, catalog: Catalog, *, document_id: str, publisher: str, published_on: str,
           segment: Segment, index: int, body: str) -> tuple[Optional[dict[str, Any]], Optional[Decision]]:
    """The claim for a candidate, or the rejection that stops it before the gate."""
    position = _locate(body, candidate.quote, candidate.quote_occurrence)
    if position is None:
        return None, _rejected("quote")
    predicate = catalog.predicates.get(candidate.predicate)
    arguments: dict[str, dict[str, Any]] = {}
    for place in sorted(candidate.places, key=lambda p: p.place):
        number = place.place
        value = place.value.model_dump() if isinstance(place.value, BaseModel) else place.value
        argument: dict[str, Any] = {"state": place.state}
        if place.state == "given" or value is not None:
            argument["value"] = value
        kind = predicate.places[number].type if predicate and number in predicate.places else None
        if kind in ("text", "entity") and isinstance(value, dict) and "quote" in value:
            found = _locate(body, value["quote"], value.get("occurrence", 1))
            if found is None:
                return None, _rejected("quote", 0, number)
            start = segment.start + found
            argument["value"] = {"span": [start, start + len(value["quote"])]}
        arguments[str(number)] = argument

    flags = [{"reason": f.reason, "resolved": False, "atom": 0,
              **({"place": f.place} if f.place is not None else {}), **({"note": f.note} if f.note is not None else {})}
             for f in candidate.flags]
    company = arguments.get("1")
    if company is not None and company["state"] == "unspecified":
        arguments["1"] = {"state": "given", "value": {"scheme": "cik", "id": publisher}}
    elif company is not None and company["state"] == "given" and isinstance(company.get("value"), dict):
        identifier = company["value"].get("id")
        if (isinstance(identifier, str) and identifier.zfill(10) != publisher.zfill(10)
                and not any(f["reason"] == "implicit_scope" for f in flags)):
            flags.append({"reason": "implicit_scope", "resolved": False, "atom": 0, "place": 1,
                          "note": "the claim is about a company other than the publisher of the document"})
    assumptions = []
    for a in candidate.assumptions:
        if a.place is not None and str(a.place) in arguments and arguments[str(a.place)]["state"] == "given":
            arguments[str(a.place)]["state"] = "assumed"
        assumptions.append({"statement": a.statement, "origin": "model", "atom": 0,
                            **({"place": a.place} if a.place is not None else {})})
    tree: dict[str, Any] = {"atom": 0}
    if candidate.negated:
        tree = {"op": "not", "args": [tree]}
    return {
        "document_id": document_id, "segment_index": index, "span_start": segment.start + position,
        "span_end": segment.start + position + len(candidate.quote), "quote": candidate.quote,
        "said_on": published_on, "tree": tree,
        "atoms": [{"predicate": candidate.predicate, "tense": "none", "arguments": arguments}],
        "flags": flags, "assumptions": assumptions}, None


def _decide(conn: sqlite3.Connection, claim: Optional[dict[str, Any]], early: Optional[Decision],
            catalog: Catalog, stored: set[str]) -> Decision:
    """Outcome, deciding check, atom, place and claim id for one candidate."""
    if claim is None:
        assert early is not None
        return early
    try:
        result = gate_check(conn, claim, catalog=catalog)
    except AxiomateError as error:
        return _error_decision(error)
    if result.outcome == "rejected":
        return _rejected(result.check or "schema", result.atom_index, result.place)
    claim["flags"] = claim["flags"] + result.flags
    try:
        saved = submit(conn, claim, catalog=catalog)
    except AxiomateError as error:
        if error.code == "claim_exists":
            return _rejected("duplicate")
        return _error_decision(error)
    if saved.claim_id in stored:
        return _rejected("duplicate")
    stored.add(saved.claim_id)
    if saved.status == "not-formalizable":
        return "flagged", result.check, result.atom_index, result.place, saved.claim_id
    return "passed", None, None, None, saved.claim_id


def interpret(conn: sqlite3.Connection, document_id: str, replies: ReplyStore, *,
              instruction_version: Optional[str] = None, model: Optional[str] = None,
              client: Optional[Client] = None, max_calls: Optional[int] = None,
              catalog: Optional[Catalog] = None) -> dict[str, Any]:
    """Propose, check and store claims for one document. See the module text."""
    instruction_version = instruction_version or INSTRUCTION_VERSION
    model = model or MODEL
    catalog = catalog or load_catalog()
    document = conn.execute(
        "SELECT kind, json_extract(attributes, '$.publisher_cik') AS publisher_cik, published_on, canonical_text"
        " FROM document WHERE id = ?", (document_id,)).fetchone()
    if document is None:
        raise AxiomateError("not_found", f"no document with id {document_id}", "document_id")
    if document["kind"] != "filing":
        raise AxiomateError("wrong_kind", f"document {document_id} is a {document['kind']}, not a filing", "document_id")
    rules_version = canonical_json({"gate": gate.RULES_VERSION})
    run_id = runs.run_id("financial", document_id, instruction_version, model, catalog.version, rules_version)
    recorded = runs.summary(conn, run_id)
    if recorded is not None:
        return recorded | {"calls_made": 0, "replies_reused": recorded["segments_selected"]}

    text = document["canonical_text"]
    segments = [Segment(r["start"], r["end"], r["kind"]) for r in conn.execute(
        "SELECT start, end, kind FROM segment WHERE document_id = ? ORDER BY idx", (document_id,))]
    selections = select(text, segments)
    requests = [(s, request_text(text, segments, s)) for s in selections]
    keys = [reply_key(instruction_version, model, catalog.version, request) for _, request in requests]
    missing = sum(replies.read(key) is None for key in keys)
    if missing and client is None:
        raise AxiomateError("reply_missing", f"{missing} of {len(keys)} selected segments have no stored reply", None)

    calls = reused = failed = 0
    records: list[Optional[dict[str, Any]]] = []
    for (_, request), key in zip(requests, keys):
        record = replies.read(key)
        if record is not None:
            reused += 1
        else:
            if max_calls is not None and calls >= max_calls:
                raise AxiomateError("call_limit_reached", f"stopped after {calls} calls; stored replies are kept", None)
            calls += 1
            try:
                answer = client(request)  # type: ignore[misc]
            except AxiomateError as error:
                if error.code != "reply_failed":
                    raise
                failed += 1
                records.append(None)
                continue
            record = {"key": key, "instruction_version": instruction_version, "catalog_version": catalog.version,
                      "model": model, "served_model": answer["served_model"], "request_text": request,
                      "reply": answer["reply"], "input_tokens": answer["input_tokens"],
                      "output_tokens": answer["output_tokens"]}
            for extra in ("cache_read_input_tokens", "cache_creation_input_tokens"):
                if extra in answer:
                    record[extra] = answer[extra]
            replies.write(record)
        records.append(record)

    outcomes: list[dict[str, Any]] = []
    stored: set[str] = set()
    publisher = document["publisher_cik"] or ""
    for (selection, _), key, record in zip(requests, keys, records):
        if record is None:
            continue
        try:
            reply = Reply.model_validate(record["reply"])
        except ValidationError:
            failed += 1
            continue
        segment = segments[selection.index]
        body = text[segment.start:segment.end]
        for seq, candidate in enumerate(reply.candidates):
            claim, early = _build(candidate, catalog, document_id=document_id, publisher=publisher,
                                  published_on=document["published_on"], segment=segment, index=selection.index,
                                  body=body)
            outcome, check, atom, place, claim_id = _decide(conn, claim, early, catalog, stored)
            outcomes.append({"run_id": run_id, "segment_index": selection.index, "reply_key": key, "seq": seq,
                             "outcome": outcome, "check": check, "atom_index": atom, "place": place,
                             "claim_id": claim_id})

    runs.record(conn, {
        "id": run_id, "producer": "financial", "document_id": document_id, "instruction_version": instruction_version,
        "model": model, "catalog_version": catalog.version, "rules_version": rules_version,
        "segments_selected": len(selections), "calls_made": calls, "replies_reused": reused,
        "replies_failed": failed}, outcomes)
    return runs.summary(conn, run_id)  # type: ignore[return-value]
