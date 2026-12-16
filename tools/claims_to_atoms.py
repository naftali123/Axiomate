"""Rewrite the first version's hand-written claims as formulas over atoms (spec 001, task T043). Run once.

The first version stored one flat record per claim. The revision stores a
formula: here always one atom of a financial predicate, under a `not` node
when the claim was denied. Field by field:

- company_cik → place 1, an entity with scheme `cik`;
- period fields → place 2, a period;
- value fields → place 3, an amount;
- basis → place 4; nature → place 5;
- comparison and baseline → place 6: a period when the value is a change
  against it, `absent` when the value is absolute;
- metric → the predicate; a claim with no metric and an `unmapped_metric`
  flag becomes `financial_figure`, whose place 7 is the span of the words
  naming the figure (listed below by claim);
- polarity `denied` → a `not` node above the atom.

A place whose fields were all empty and flagged becomes `unspecified`; a
place any of whose fields was assumed becomes `assumed`, and the assumption
names that place. Flags and assumptions on the metric name the atom only.

Spans in the fixtures are offsets inside the quote; tests add the quote's
position in the stored text.

Each rewrite is turned back into the flat form and compared with the
original field by field before anything is written. The one loss is
allowed and listed: the currency of an amount the text does not give.

Usage: python tools/claims_to_atoms.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GOOD = ROOT / "tests" / "fixtures" / "claims" / "good"

AMOUNT = ("value_kind", "value_low", "value_high", "stated_value", "stated_scale", "unit", "currency")
PERIOD = ("period_kind", "fiscal_year", "fiscal_period", "period_start", "period_end")
BASELINE = ("baseline_start", "baseline_end", "comparison")
PLACE_OF = {
    "company_cik": 1, **{f: 2 for f in PERIOD}, **{f: 3 for f in AMOUNT}, "basis": 4, "nature": 5,
    **{f: 6 for f in BASELINE},
}
# Words naming a figure that is none of the four metrics, by claim.
LABELS = {"geospace_fy2021q3_rental_revenue": "Rental revenue"}


def _amount(c: dict) -> dict:
    return {"precision": c["value_kind"], "low": c["value_low"], "high": c["value_high"],
            "stated": c["stated_value"], "scale": c["stated_scale"], "unit": c["unit"],
            "currency": None if c["unit"] == "percent" else c["currency"]}


def _period(c: dict) -> dict:
    return {"kind": c["period_kind"], "fiscal_year": c["fiscal_year"], "fiscal_period": c["fiscal_period"],
            "start": c["period_start"], "end": c["period_end"]}


def _baseline(c: dict) -> dict:
    return {"kind": "duration", "fiscal_year": None, "fiscal_period": None,
            "start": c["baseline_start"], "end": c["baseline_end"]}


def to_atoms(old: dict) -> dict:
    """The fixture in the atom form."""
    c = old["claim"]
    flagged = {PLACE_OF.get(f["field"]) for f in old["flags"] if not f["resolved"] and f["field"]}
    assumed = {PLACE_OF.get(a["field"]) for a in old["assumptions"] if a["field"]}
    values = {1: {"scheme": "cik", "id": c["company_cik"]}, 2: _period(c), 3: _amount(c),
              4: c["basis"], 5: c["nature"]}
    arguments = {}
    for place, value in values.items():
        fields = [f for f, p in PLACE_OF.items() if p == place and f != "currency"]
        if all(c[f] is None for f in fields):
            assert place in flagged, (old["name"], place)
            arguments[str(place)] = {"state": "unspecified"}
        else:
            arguments[str(place)] = {"state": "assumed" if place in assumed else "given", "value": value}
    if c["comparison"] == "change_vs_period":
        arguments["6"] = {"state": "assumed" if 6 in assumed else "given", "value": _baseline(c)}
    else:
        assert c["baseline_start"] is None and c["baseline_end"] is None
        arguments["6"] = {"state": "absent"}

    predicate = c["metric"]
    if predicate is None:
        assert any(f["reason"] == "unmapped_metric" and f["field"] == "metric" for f in old["flags"]), old["name"]
        predicate = "financial_figure"
        label = LABELS[old["name"]]
        start = old["quote"].index(label)
        arguments["7"] = {"state": "given", "value": {"span": [start, start + len(label)]}}
    atom = {"predicate": predicate, "tense": "none", "arguments": arguments}
    tree = {"atom": 0} if c["polarity"] == "affirmed" else {"op": "not", "args": [{"atom": 0}]}

    def target(field):
        if field is None:
            return {}
        if field == "metric":
            return {"atom": 0}
        if field == "polarity":
            return {}
        return {"atom": 0, "place": PLACE_OF[field]}

    flags = []
    for f in old["flags"]:
        flag = {"reason": f["reason"], **target(f["field"]), "resolved": f["resolved"]}
        if f.get("note") is not None:
            flag["note"] = f["note"]
        flags.append(flag)
    assumptions = [{"statement": a["statement"], **target(a["field"]), "origin": a["origin"]}
                   for a in old["assumptions"]]
    return {
        "name": old["name"], "document": old["document"], "quote": old["quote"],
        "quote_occurrence": old["quote_occurrence"],
        "claim": {"said_on": c["said_on"], "tree": tree, "atoms": [atom]},
        "flags": flags, "assumptions": assumptions,
        "expected_status": old["expected_status"], "checked_against": old["checked_against"],
    }


def to_flat(new: dict) -> dict:
    """The atom form turned back into the first version's fields, for the comparison."""
    atom = new["claim"]["atoms"][0]
    args = {int(k): v for k, v in atom["arguments"].items()}
    value = {p: a.get("value") for p, a in args.items()}
    amount = value.get(3) or {}
    period = value[2] or {}
    baseline = value.get(6)
    flat = {
        "company_cik": value[1]["id"] if value[1] else None,
        "metric": None if atom["predicate"] == "financial_figure" else atom["predicate"],
        "value_kind": amount.get("precision"), "value_low": amount.get("low"), "value_high": amount.get("high"),
        "stated_value": amount.get("stated"), "stated_scale": amount.get("scale"), "unit": amount.get("unit"),
        "currency": amount.get("currency"),
        "period_kind": period.get("kind"), "fiscal_year": period.get("fiscal_year"),
        "fiscal_period": period.get("fiscal_period"), "period_start": period.get("start"),
        "period_end": period.get("end"),
        "basis": value[4], "nature": value[5],
        "comparison": "absolute" if args[6]["state"] == "absent" else "change_vs_period",
        "baseline_start": baseline["start"] if baseline else None,
        "baseline_end": baseline["end"] if baseline else None,
        "polarity": "denied" if "op" in new["claim"]["tree"] else "affirmed",
        "said_on": new["claim"]["said_on"],
    }
    return flat


def differences(old: dict, new: dict) -> list[str]:
    """Fields that differ between the original and the rewrite turned back, beyond the listed loss."""
    flat = to_flat(new)
    found = []
    for field, original in old["claim"].items():
        if flat[field] == original:
            continue
        if field == "currency" and new["claim"]["atoms"][0]["arguments"]["3"]["state"] == "unspecified":
            continue  # the listed loss: no amount, so no currency
        found.append(f"{field}: {original!r} became {flat[field]!r}")
    for key in ("name", "document", "quote", "quote_occurrence", "expected_status", "checked_against"):
        if old[key] != new[key]:
            found.append(key)
    if [(f["reason"], f["resolved"], f.get("note")) for f in old["flags"]] != \
            [(f["reason"], f["resolved"], f.get("note")) for f in new["flags"]]:
        found.append("flags")
    if [(a["statement"], a["origin"]) for a in old["assumptions"]] != \
            [(a["statement"], a["origin"]) for a in new["assumptions"]]:
        found.append("assumptions")
    return found


def main() -> int:
    rewrites = {}
    for path in sorted(GOOD.glob("*.json")):
        old = json.loads(path.read_text(encoding="utf-8"))
        if "atoms" in old["claim"]:
            print(f"{path.name}: already rewritten", file=sys.stderr)
            return 1
        new = to_atoms(old)
        problems = differences(old, new)
        if problems:
            print(f"{path.name}: {'; '.join(problems)}", file=sys.stderr)
            return 1
        rewrites[path] = new
    for path, new in rewrites.items():
        path.write_text(json.dumps(new, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"rewrote {len(rewrites)} claims; each matches its original field by field")
    return 0


if __name__ == "__main__":
    sys.exit(main())
