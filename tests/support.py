"""Shared helpers for tests that need stored filings and claim fixtures."""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

from axiomate.documents.ingest import ingest

FIXTURES = Path(__file__).resolve().parent / "fixtures"
DOCS = FIXTURES / "documents"
MANIFEST = json.loads((DOCS / "manifest.json").read_text(encoding="utf-8"))
GOOD = sorted((FIXTURES / "claims" / "good").glob("*.json"))
BAD = sorted((FIXTURES / "claims" / "bad").glob("*.json"))


def provenance(entry: dict) -> dict:
    filed = entry["filed_on"]
    return {
        "kind": "filing", "language": "en", "format": entry["format"],
        "published_on": f"{filed[:4]}-{filed[4:6]}-{filed[6:]}",
        "attributes": {"publisher_cik": entry["cik"], "document_type": "quarterly_report"},
    }


def ingest_all(conn) -> dict[str, str]:
    """Ingest the ten sample filings; return document ids by file name."""
    return {e["file"]: ingest(conn, (DOCS / e["file"]).read_bytes(), **provenance(e)).document_id for e in MANIFEST}


def document_ids() -> dict[str, str]:
    return {e["file"]: e["sha256"] for e in MANIFEST}


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def good(name: str) -> dict:
    return load(FIXTURES / "claims" / "good" / f"{name}.json")


def locate(conn, document_id: str, quote: str, occurrence: int = 1) -> tuple[int, int, int]:
    """Offsets of the n-th occurrence of `quote` and the index of the segment holding it."""
    text = conn.execute("SELECT canonical_text FROM document WHERE id = ?", (document_id,)).fetchone()[0]
    start = -1
    for _ in range(occurrence):
        start = text.index(quote, start + 1)
    end = start + len(quote)
    row = conn.execute(
        "SELECT idx FROM segment WHERE document_id = ? AND start <= ? AND end >= ?", (document_id, start, end)).fetchone()
    assert row is not None, "quote does not lie inside one segment"
    return start, end, row[0]


def shift_spans(claim: dict, by: int) -> dict:
    """Move every span inside a claim's tree and atoms by `by` characters: cues, triggers, argument spans
    and span values. Fixtures write them as offsets inside the quote."""
    def tree(node):
        if "cue" in node:
            node["cue"] = [node["cue"][0] + by, node["cue"][1] + by]
        for arg in node.get("args", []):
            tree(arg)

    tree(claim["tree"])
    for atom in claim["atoms"]:
        if "trigger" in atom:
            atom["trigger"] = [atom["trigger"][0] + by, atom["trigger"][1] + by]
        for argument in atom["arguments"].values():
            if "span" in argument:
                argument["span"] = [argument["span"][0] + by, argument["span"][1] + by]
            value = argument.get("value")
            if isinstance(value, dict) and set(value) == {"span"}:
                value["span"] = [value["span"][0] + by, value["span"][1] + by]
    return claim


def submission(conn, fixture: dict) -> dict:
    """The claim a caller would submit for a good-claim fixture, with every span in stored-text offsets."""
    document_id = document_ids()[fixture["document"]]
    start, end, index = locate(conn, document_id, fixture["quote"], fixture["quote_occurrence"])
    claim = {
        "document_id": document_id, "segment_index": index, "span_start": start, "span_end": end,
        "quote": fixture["quote"], "said_on": fixture["claim"]["said_on"],
        "tree": copy.deepcopy(fixture["claim"]["tree"]), "atoms": copy.deepcopy(fixture["claim"]["atoms"]),
        "flags": copy.deepcopy(fixture["flags"]), "assumptions": copy.deepcopy(fixture["assumptions"]),
        "status": fixture["expected_status"],
    }
    return shift_spans(claim, start)


_STEP = re.compile(r"\.?([^.\[\]]+)|\[(\d+)\]")


def _steps(path: str) -> list:
    """`claim.atoms[0].arguments.3.value` → ["atoms", 0, "arguments", "3", "value"]."""
    path = path.removeprefix("claim.")
    return [name if index is None else int(index) for name, index in
            ((m.group(1), m.group(2)) for m in _STEP.finditer(path))]


def _parent(claim, path: str):
    steps = _steps(path)
    node = claim
    for step in steps[:-1]:
        node = node[step]
    return node, steps[-1]


def _segment(conn, claim) -> tuple[int, int]:
    return conn.execute("SELECT start, end FROM segment WHERE document_id = ? AND idx = ?",
                        (claim["document_id"], claim["segment_index"])).fetchone()


def corrupt(conn, claim: dict, operations: list[dict]) -> dict:
    """Apply the operations of a bad-claim fixture to a submission.

    - set / delete: a value at a path such as `claim.atoms[0].arguments.3.value.low`;
    - set_document_id, set_quote, set_status: as named;
    - shift_span: move the claim's span by `by` characters, forward when it stays inside its segment,
      otherwise backward;
    - extend_past_segment: end the claim's span `by` characters past its segment;
    - span_past_segment: set the span at `path` (a cue, trigger, argument span or span value) to start at
      the end of the claim's segment.
    """
    claim = copy.deepcopy(claim)
    for op in operations:
        kind = op["op"]
        if kind == "set":
            node, key = _parent(claim, op["path"])
            node[key] = copy.deepcopy(op["value"])
        elif kind == "delete":
            node, key = _parent(claim, op["path"])
            del node[key]
        elif kind == "set_document_id":
            claim["document_id"] = op["value"]
        elif kind == "set_quote":
            claim["quote"] = op["value"]
        elif kind == "set_status":
            claim["status"] = op["value"]
        elif kind in ("shift_span", "extend_past_segment"):
            seg_start, seg_end = _segment(conn, claim)
            if kind == "extend_past_segment":
                claim["span_end"] = seg_end + op["by"]
            else:
                by = op["by"] if claim["span_end"] + op["by"] <= seg_end else -op["by"]
                assert claim["span_start"] + by >= seg_start
                claim["span_start"] += by
                claim["span_end"] += by
        elif kind == "span_past_segment":
            _, seg_end = _segment(conn, claim)
            node, key = _parent(claim, op["path"])
            node[key] = [seg_end, seg_end + 3]
        else:
            raise ValueError(kind)
    return claim
