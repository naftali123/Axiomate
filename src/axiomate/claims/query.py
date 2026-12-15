"""Reading claims back from the store."""
from __future__ import annotations

import json
import sqlite3
from typing import Any, Optional

from axiomate.claims import formula
from axiomate.errors import AxiomateError


def _row(conn: sqlite3.Connection, claim_id: str, version: Optional[int]) -> sqlite3.Row:
    if version is None:
        row = conn.execute("SELECT * FROM claim WHERE id = ? ORDER BY version DESC LIMIT 1", (claim_id,)).fetchone()
    else:
        row = conn.execute("SELECT * FROM claim WHERE id = ? AND version = ?", (claim_id, version)).fetchone()
    if row is None:
        wanted = f"claim {claim_id}" + (f" version {version}" if version is not None else "")
        raise AxiomateError("not_found", f"no {wanted}", "claim_id")
    return row


def _target(row: sqlite3.Row, data: dict) -> dict:
    for key, column in (("atom", "atom_index"), ("place", "place")):
        if row[column] is not None:
            data[key] = row[column]
    return data


def _stored(conn: sqlite3.Connection, row: sqlite3.Row) -> formula.Claim:
    key = (row["id"], row["version"])
    atoms = []
    for atom in conn.execute(
            "SELECT * FROM atom WHERE claim_id = ? AND claim_version = ? ORDER BY idx", key).fetchall():
        arguments = {}
        for arg in conn.execute(
                "SELECT * FROM argument WHERE claim_id = ? AND claim_version = ? AND atom_index = ? ORDER BY place",
                (*key, atom["idx"])):
            data: dict[str, Any] = {"state": arg["state"]}
            if arg["value"] is not None:
                data["value"] = json.loads(arg["value"])
            if arg["span_start"] is not None:
                data["span"] = [arg["span_start"], arg["span_end"]]
            arguments[str(arg["place"])] = data
        item: dict[str, Any] = {"predicate": atom["predicate"], "tense": atom["tense"], "arguments": arguments}
        if atom["trigger_start"] is not None:
            item["trigger"] = [atom["trigger_start"], atom["trigger_end"]]
        atoms.append(item)
    flags = [_target(r, {"reason": r["reason"], "resolved": bool(r["resolved"]),
                         **({"note": r["note"]} if r["note"] is not None else {})})
             for r in conn.execute(
                 "SELECT * FROM flag WHERE claim_id = ? AND claim_version = ? ORDER BY seq", key)]
    assumptions = [_target(r, {"statement": r["statement"], "origin": r["origin"]})
                   for r in conn.execute(
                       "SELECT * FROM assumption WHERE claim_id = ? AND claim_version = ? ORDER BY seq", key)]
    claim = formula.parse_claim({
        "document_id": row["document_id"], "span_start": row["span_start"], "span_end": row["span_end"],
        "quote": row["quote"], "said_on": row["said_on"], "tree": json.loads(row["tree"]), "atoms": atoms,
        "flags": flags, "assumptions": assumptions, "status": row["status"],
        "segment_index": row["segment_index"], "catalog_version": row["catalog_version"]})
    return claim


def load_canonical(conn: sqlite3.Connection, claim_id: str, version: int) -> dict[str, Any]:
    """The stored claim in canonical form, without its id and version."""
    return formula.canonical(_stored(conn, _row(conn, claim_id, version)))


def get_claim(conn: sqlite3.Connection, claim_id: str, version: Optional[int] = None) -> dict[str, Any]:
    """One claim in canonical form plus its id and version; the latest version unless one is named."""
    row = _row(conn, claim_id, version)
    return {"claim_id": row["id"], "version": row["version"], **formula.canonical(_stored(conn, row))}


def list_claims(conn: sqlite3.Connection, **query: Any) -> list[dict[str, Any]]:
    raise NotImplementedError("list_claims is rewritten by a later task")


def claim_source(conn: sqlite3.Connection, claim_id: str, version: Optional[int] = None) -> dict[str, Any]:
    """Where a claim comes from: its document, publication date, sentence and exact span."""
    claim = get_claim(conn, claim_id, version)
    row = conn.execute(
        "SELECT d.published_on, substr(d.canonical_text, s.start + 1, s.end - s.start) AS segment_text"
        " FROM document d JOIN segment s ON s.document_id = d.id WHERE d.id = ? AND s.idx = ?",
        (claim["document_id"], claim["segment_index"])).fetchone()
    return {
        "claim_id": claim["claim_id"], "version": claim["version"], "document_id": claim["document_id"],
        "published_on": row["published_on"], "segment_index": claim["segment_index"],
        "segment_text": row["segment_text"], "span_start": claim["span_start"], "span_end": claim["span_end"],
        "quote": claim["quote"],
    }
