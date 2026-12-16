"""Draw the prose sample: passed claims from running prose, for a person to judge.

Claims in sentences have no tags to compare with. A fixed rule picks about
`size` of them: all passed claims whose segment is a sentence, in the order of
the split file and then of the text, and from that list every n-th one, where
n is the list length divided by `size`, rounded down, and at least 1. The rule
uses nothing about a claim's content, so the choice cannot favour easy cases.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Optional

from axiomate import gate
from axiomate.claims.query import get_claim
from axiomate.claims.values import canonical_json
from axiomate.errors import AxiomateError
from axiomate.interpret.prompt import INSTRUCTION_VERSION, MODEL
from axiomate.registry.registry import load_catalog
from axiomate.store import runs

def prose_sample(conn: sqlite3.Connection, split: str, *, size: int = 30, splits_path: str | Path = "eval/splits.json",
                 instruction_version: Optional[str] = None, model: Optional[str] = None) -> dict[str, Any]:
    instruction_version = instruction_version or INSTRUCTION_VERSION
    model = model or MODEL
    splits_path = Path(splits_path)
    splits = json.loads(splits_path.read_text(encoding="utf-8"))
    if split not in splits:
        raise AxiomateError("not_found", f"the split file has no data set named {split}", "split")
    root = splits_path.resolve().parent.parent
    population: list[dict[str, Any]] = []
    for entry in splits[split]:
        manifest = {e["file"]: e for e in json.loads((root / entry["filings"] / "manifest.json").read_text(encoding="utf-8"))}
        document_id = manifest[entry["file"]]["sha256"]
        run_id = runs.run_id("financial", document_id, instruction_version, model, load_catalog().version,
                             canonical_json({"gate": gate.RULES_VERSION}))
        if conn.execute("SELECT 1 FROM run WHERE id = ?", (run_id,)).fetchone() is None:
            raise AxiomateError("not_found", f"{entry['file']} has no interpretation run for these instructions and model", "split")
        text = conn.execute("SELECT canonical_text FROM document WHERE id = ?", (document_id,)).fetchone()[0]
        passed = [get_claim(conn, r["claim_id"]) for r in conn.execute(
            "SELECT DISTINCT claim_id FROM outcome WHERE run_id = ? AND outcome = 'passed'", (run_id,))]
        for claim in sorted(passed, key=lambda c: (c["span_start"], c["claim_id"])):
            segment = conn.execute("SELECT start, end, kind FROM segment WHERE document_id = ? AND idx = ?",
                                   (document_id, claim["segment_index"])).fetchone()
            if segment["kind"] != "sentence":
                continue
            population.append({
                "file": entry["file"], "claim_id": claim["claim_id"], "sentence": text[segment["start"]:segment["end"]],
                "quote": claim["quote"], "reading": {"tree": claim["tree"], "atoms": claim["atoms"]},
                "assumptions": [a["statement"] for a in claim["assumptions"]]})
    step = max(len(population) // size, 1) if size > 0 else 1
    return {"data_set": split, "population": len(population), "step": step, "sample": population[::step][:size]}
