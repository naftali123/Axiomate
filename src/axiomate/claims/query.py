"""Reading claims back from the store."""
from __future__ import annotations

import json
import sqlite3
from typing import Any, Optional

from axiomate.claims import formula, values
from axiomate.errors import AxiomateError
from axiomate.registry.registry import Catalog, Place, load_catalog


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


_FIELDS = {
    "entity": ("scheme", "id"),
    "period": ("kind", "fiscal_year", "fiscal_period", "start", "end"),
    "amount": ("precision", "low", "high", "stated", "scale", "unit", "currency"),
    "enum": (),
}
_NUMBER_FIELDS = ("low", "high", "stated")


def _read_value(place: Place, field: Optional[str], value: Any, path: str) -> Any:
    """The query value in the form the store keeps it, or schema_invalid."""
    def bad(why: str) -> AxiomateError:
        return AxiomateError("schema_invalid", f"{path}: {why}", path)

    if place.type == "enum":
        if not isinstance(value, str):
            raise bad("must be text")
        return value
    if place.type == "entity" and field == "id" and "cik" in (place.schemes or ()):
        text = str(value) if isinstance(value, int) and not isinstance(value, bool) else value
        if not (isinstance(text, str) and text.isascii() and text.isdigit() and len(text) <= 10):
            raise bad("a cik is up to ten digits")
        return text.zfill(10)
    if field == "fiscal_year":
        if isinstance(value, str) and value.isascii() and value.isdigit():
            return int(value)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
        raise bad("must be a whole number")
    if field in _NUMBER_FIELDS:
        try:
            return values.plain_decimal(value)
        except (ValueError, ArithmeticError):
            raise bad("must be a plain decimal number") from None
    if not isinstance(value, str):
        raise bad("must be text")
    return value


def list_claims(conn: sqlite3.Connection, predicate: str, arguments: Optional[dict[str, Any]] = None, *,
                all_versions: bool = False, catalog: Optional[Catalog] = None) -> list[dict[str, Any]]:
    """Claims with an atom of the predicate whose arguments match every path; see plan decision 15."""
    catalog = catalog or load_catalog()
    if predicate not in catalog.predicates:
        raise AxiomateError("unknown_predicate", f"unknown predicate {predicate!r}", "predicate")
    places = catalog.predicates[predicate].places
    conditions, params = [], []
    for path, wanted in (arguments or {}).items():
        number, _, field = path.partition(".")
        if not (number.isascii() and number.isdigit() and int(number) >= 1):
            raise AxiomateError("schema_invalid", f"{path}: the place must be a positive whole number", path)
        place = places.get(int(number))
        if place is None:
            raise AxiomateError("unknown_place", f"{path}: {predicate} has no place {number}", path)
        allowed = _FIELDS.get(place.type, ())
        if place.type == "enum":
            if field or "." in path:
                raise AxiomateError("schema_invalid", f"{path}: an enum place has no fields", path)
            expression = "json_extract(g.value, '$')"
        else:
            if field not in allowed:
                raise AxiomateError("schema_invalid", f"{path}: {place.type} places have no field {field!r}", path)
            expression = f"json_extract(g.value, '$.{field}')"
        value = _read_value(place, field or None, wanted, path)
        conditions.append(
            "EXISTS (SELECT 1 FROM argument g WHERE g.claim_id = a.claim_id AND g.claim_version = a.claim_version"
            f" AND g.atom_index = a.idx AND g.place = ? AND g.state IN ('given', 'assumed') AND {expression} = ?)")
        params += [int(number), value]
    where = " AND ".join(["a.predicate = ?", *conditions])
    latest = "" if all_versions else (
        " AND a.claim_version = (SELECT MAX(version) FROM claim WHERE id = a.claim_id)")
    rows = conn.execute(
        f"SELECT a.claim_id, a.claim_version, MIN(a.idx) AS first_atom FROM atom a WHERE {where}{latest}"
        " GROUP BY a.claim_id, a.claim_version", (predicate, *params)).fetchall()
    period_place = next((n for n, p in sorted(places.items()) if p.type == "period"), None)
    found = []
    for row in rows:
        claim = get_claim(conn, row["claim_id"], row["claim_version"])
        end = ""
        if period_place is not None:
            matched = claim["atoms"][row["first_atom"]]
            value = matched["arguments"].get(str(period_place), {}).get("value")
            if isinstance(value, dict) and isinstance(value.get("end"), str):
                end = value["end"]
        found.append(((end, claim["said_on"], claim["document_id"], claim["segment_index"],
                       claim["claim_id"], claim["version"]), claim))
    found.sort(key=lambda item: item[0])
    return [claim for _, claim in found]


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
