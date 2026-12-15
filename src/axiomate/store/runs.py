"""Runs and their outcomes: the only module that writes the `run` and `outcome` tables (plan decision 14)."""
from __future__ import annotations

import hashlib
import sqlite3
from typing import Any, Optional

from axiomate.claims.values import canonical_json
from axiomate.store import db

_RUN = ("id", "producer", "document_id", "instruction_version", "model", "catalog_version", "rules_version",
        "segments_selected", "calls_made", "replies_reused", "replies_failed")
_OUTCOME = ("run_id", "segment_index", "reply_key", "seq", "outcome", "check", "atom_index", "place", "claim_id")
_COUNTS = ("segments_selected", "calls_made", "replies_reused", "replies_failed")


def run_id(producer: str, document_id: str, instruction_version: str, model: str, catalog_version: str,
           rules_version: str) -> str:
    key = canonical_json([producer, document_id, instruction_version, model, catalog_version, rules_version])
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def record(conn: sqlite3.Connection, run: dict[str, Any], outcomes: list[dict[str, Any]]) -> None:
    """Store a run and its outcomes in one transaction."""
    with db.transaction(conn):
        conn.execute(f"INSERT INTO run ({', '.join(_RUN)}) VALUES ({', '.join('?' * len(_RUN))})",
                     [run[name] for name in _RUN])
        conn.executemany(
            'INSERT INTO outcome (run_id, segment_index, reply_key, seq, outcome, "check", atom_index, place, claim_id)'
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [[o.get(name) for name in _OUTCOME] for o in outcomes])


def summary(conn: sqlite3.Connection, run_id: str) -> Optional[dict[str, Any]]:
    row = conn.execute(f"SELECT {', '.join(_COUNTS)} FROM run WHERE id = ?", (run_id,)).fetchone()
    if row is None:
        return None
    counts = {r["outcome"]: r["n"] for r in conn.execute(
        "SELECT outcome, count(*) AS n FROM outcome WHERE run_id = ? GROUP BY outcome", (run_id,))}
    result: dict[str, Any] = {"run_id": run_id, **{name: row[name] for name in _COUNTS}}
    result["candidates"] = sum(counts.values())
    for name in ("passed", "flagged", "rejected"):
        result[name] = counts.get(name, 0)
    return result
