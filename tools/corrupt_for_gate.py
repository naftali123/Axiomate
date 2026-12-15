"""Generate the gate's test cases: probes and corrupted claims.

Probes are mechanical claims on spans of the form "approximately $X million"
found in the development filings, in sentences that name none of the four
metrics. Their predicate (an assumption without a place) and period (place 2,
state "assumed") are placeholders backed by assumptions; they exist to test
how the gate reads hedged, scaled figures in running prose, and are not
counted as correct claims. Claims are in the atom form of spec 001, built with
tools/claims_from_facts.py `atom_claim`.

Each corrupted claim names its base claim, the kind of corruption, the
operations to apply (paths as in tests/support.py `corrupt`, one `set` per
changed field), the check that must catch it, and the atom and place it is
about (always atom 0; place 3 for value, scale, sign and hedge, 2 for period,
none for predicate). Kinds:

  digit       stated and normalized value changed together; the quote is not
  scale       scale changed, normalized value recomputed; the quote names the scale
  sign        sign of the normalized value flipped
  period      period moved by a year; the quote states the period
  predicate   predicate replaced by another financial predicate whose amount
              units include the amount's unit; the row label names the original
  hedge       "approximate" replaced by "exact"; the quote says "approximately"
  assumption  the assumption behind the scale (place 3) or the period (place 2)
              deleted and that place set to "given", so the claim stays valid

The expected results are fixed here by construction, not by running the gate.
Deterministic: the same inputs always give the same files.

Usage: python tools/claims_from_facts.py && python tools/corrupt_for_gate.py
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from axiomate.documents.html_text import canonical_from_html  # noqa: E402
from axiomate.documents.segment import segment  # noqa: E402
from claims_from_facts import KEYWORDS, atom_claim, fiscal_label  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"
DOCS = FIXTURES / "documents"
GATE = FIXTURES / "gate"
CATALOG = json.loads((ROOT / "src" / "axiomate" / "registry" / "catalog.json").read_text(encoding="utf-8"))["predicates"]
PER_KIND = 12
FACTOR = {"units": Decimal(1), "thousands": Decimal(1000), "millions": Decimal(10) ** 6, "billions": Decimal(10) ** 9}
PROBE = re.compile(r"approximately \$(\d+(?:\.\d+)?) (million|thousand|billion)\b")
NEGATIVE_NEAR = re.compile(r"decreas|declin|loss|lower|reduc|fell|drop|\($", re.IGNORECASE)
PERIOD_IN_QUOTE = re.compile(r"months\s+ended|quarter\s+of|months\s+of\s+\d{4}|\d{4}'s\s+\w+\s+quarter", re.IGNORECASE)


def plain(number: Decimal) -> str:
    text = format(number, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


AMOUNT = "claim.atoms[0].arguments.3"
PERIOD = "claim.atoms[0].arguments.2"
FINANCIAL = ("revenue", "net_income", "earnings_per_share", "operating_cash_flow")


def set_(path, value):
    return {"op": "set", "path": path, "value": value}


def amount(claim: dict) -> dict:
    """Place 3 of the claim's atom, or {} when it has no value."""
    return claim["atoms"][0]["arguments"]["3"].get("value") or {}


def period(claim: dict) -> dict:
    return claim["atoms"][0]["arguments"]["2"].get("value") or {}


def amount_sets(low: str, high: str, **more) -> list[dict]:
    return [set_(f"{AMOUNT}.value.{k}", v) for k, v in {**more, "low": low, "high": high}.items()]


def shift_year(day: str, by: int) -> str:
    year, rest = int(day[:4]) + by, day[4:]
    return f"{year}{'-02-28' if rest == '-02-29' else rest}"


def build_probes() -> list[dict]:
    manifest = json.loads((DOCS / "manifest.json").read_text(encoding="utf-8"))
    probes = []
    for entry in manifest:
        if entry["format"] != "html":
            continue
        text = canonical_from_html((DOCS / entry["file"]).read_text(encoding="utf-8"))
        end = date(int(entry["period_end"][:4]), int(entry["period_end"][4:6]), int(entry["period_end"][6:]))
        start = date(end.year if end.month > 2 else end.year - 1, (end.month - 3) % 12 + 1, 1)
        label = fiscal_label(start, end, entry["fiscal_year_end"])
        filed = entry["filed_on"]
        taken = 0
        for index, part in enumerate(segment(text, "html")):
            if part.kind != "sentence" or taken >= 4:
                continue
            body = text[part.start:part.end]
            match = PROBE.search(body)
            if not match or NEGATIVE_NEAR.search(body[max(0, match.start() - 30):match.start()]):
                continue
            if any(word in body.lower() for words in KEYWORDS.values() for word in words):
                continue  # the placeholder metric must not collide with a metric the sentence names
            taken += 1
            scale = match.group(2) + "s"
            value = plain(Decimal(match.group(1)) * FACTOR[scale])
            name = f"probe__{Path(entry['file']).stem}__{index}"
            flat = {
                "company_cik": entry["cik"], "metric": "revenue", "value_kind": "approximate",
                "value_low": value, "value_high": value, "stated_value": match.group(1), "stated_scale": scale,
                "unit": "currency", "currency": "USD", "period_kind": "duration",
                "fiscal_year": label[0], "fiscal_period": label[1],
                "period_start": start.isoformat(), "period_end": end.isoformat(),
                "basis": "reported", "nature": "actual", "comparison": "absolute",
                "baseline_start": None, "baseline_end": None, "polarity": "affirmed",
                "document_id": entry["sha256"], "segment_index": index,
                "span_start": part.start + match.start(), "span_end": part.start + match.end(),
                "said_on": f"{filed[:4]}-{filed[4:6]}-{filed[6:]}",
            }
            assumptions = [
                {"statement": "Probe: the metric is a placeholder", "field": "metric", "origin": "human"},
                {"statement": "Probe: the period is a placeholder", "field": "period_start", "origin": "human"},
            ]
            probes.append({"name": name, "claim": atom_claim(name, flat, assumptions, match.group(0))})
    return probes


def main() -> int:
    facts = json.loads((GATE / "from_facts.json").read_text(encoding="utf-8"))["claims"]
    hand = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((FIXTURES / "claims" / "good").glob("*.json"))]
    probes = build_probes()
    (GATE / "probes.json").write_text(json.dumps(probes, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    cases: list[dict] = []

    def add(kind, base_set, base, check, outcome, place, operations):
        cases.append({"name": f"{kind}__{base}__{sum(c['kind'] == kind for c in cases):02d}", "kind": kind,
                      "base_set": base_set, "base": base, "operations": operations, "expected_check": check,
                      "expected_outcome": outcome, "expected_atom": 0, "expected_place": place})

    def count(kind):
        return sum(c["kind"] == kind for c in cases)

    # digit: every fourth facts claim, so that all filings and metrics appear
    for item in facts[::4]:
        claim = item["claim"]
        if count("digit") >= PER_KIND:
            break
        value = amount(claim)
        stated = value["stated"]
        changed = str(int(stated[0]) % 9 + 1) + stated[1:]
        sign = -1 if value["low"].startswith("-") else 1
        normalized = plain(sign * Decimal(changed) * FACTOR[value["scale"]])
        add("digit", "facts", item["name"], "value", "rejected", 3, amount_sets(normalized, normalized, stated=changed))

    # scale: prose claims whose quote names the scale
    scaled = [("hand", h["name"], h["claim"], h["quote"]) for h in hand] + [("probe", p["name"], p["claim"], p["claim"]["quote"]) for p in probes]
    for base_set, name, claim, quote in scaled:
        value = amount(claim)
        if count("scale") >= PER_KIND or value.get("scale") != "millions" or "million" not in quote:
            continue
        sign = -1 if value["low"].startswith("-") else 1
        normalized = plain(sign * Decimal(value["stated"]) * FACTOR["thousands"])
        add("scale", base_set, name, "scale", "rejected", 3, amount_sets(normalized, normalized, scale="thousands"))

    # sign: half from negative figures, half from positive ones
    negatives = [f for f in facts if amount(f["claim"])["low"].startswith("-")][::3][: PER_KIND // 2]
    positives = [f for f in facts if not amount(f["claim"])["low"].startswith("-")][::5][: PER_KIND // 2]
    for item in negatives + positives:
        low = amount(item["claim"])["low"]
        flipped = low[1:] if low.startswith("-") else "-" + low
        add("sign", "facts", item["name"], "sign", "rejected" if low.startswith("-") else None, 3,
            amount_sets(flipped, flipped))

    # period: hand claims whose quote states the period, moved one year back and one year forward
    for by in (-1, 1):
        for item in hand:
            claim = item["claim"]
            if count("period") >= PER_KIND or item["expected_status"] == "not-formalizable" or not PERIOD_IN_QUOTE.search(item["quote"]):
                continue
            moved = period(claim)
            add("period", "hand", item["name"], "period", "rejected", 2, [
                set_(f"{PERIOD}.value.start", shift_year(moved["start"], by)),
                set_(f"{PERIOD}.value.end", shift_year(moved["end"], by)),
                set_(f"{PERIOD}.value.fiscal_year", moved["fiscal_year"] + by)])

    # predicate: rows whose label names the predicate, relabelled as one the row does not mention; the
    # replacement takes the amount's unit, so the claim still satisfies the catalog
    units = {x["id"]: next(p["units"] for p in x["places"] if p["place"] == 3) for x in CATALOG if x["id"] in FINANCIAL}
    for item in facts[::3]:
        claim = item["claim"]
        atom = claim["atoms"][0]
        if count("predicate") >= PER_KIND or any("place" not in a for a in claim["assumptions"]):
            continue
        row = item["segment_text"].lower()
        unit = amount(claim)["unit"]
        target = next((m for m in ("revenue", "net_income", "operating_cash_flow")
                       if m != atom["predicate"] and unit in units[m] and not any(word in row for word in KEYWORDS[m])), None)
        if target and atom["predicate"] != "earnings_per_share":
            add("predicate", "facts", item["name"], "predicate", None, None, [set_("claim.atoms[0].predicate", target)])

    # hedge: probes say "approximately"
    for probe in probes[:PER_KIND]:
        add("hedge", "probe", probe["name"], "hedge", "flagged", 3, [set_(f"{AMOUNT}.value.precision", "exact")])

    # assumption: remove what backs the scale or the period, and mark that place given
    backed = [f for f in facts if any(a.get("place") == 3 for a in f["claim"]["assumptions"])][::6]
    for number, item in enumerate(backed[:PER_KIND]):
        place, check = ((3, "scale"), (2, "period"))[number % 2]
        index = next(i for i, a in enumerate(item["claim"]["assumptions"]) if a.get("place") == place)
        add("assumption", "facts", item["name"], check, "flagged", place,
            [{"op": "delete", "path": f"claim.assumptions[{index}]"},
             set_(f"claim.atoms[0].arguments.{place}.state", "given")])

    (GATE / "corrupted.json").write_text(json.dumps(cases, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    kinds = sorted({c["kind"] for c in cases})
    print(len(probes), "probes;", ", ".join(f"{k} {count(k)}" for k in kinds))
    short = [k for k in ("digit", "scale", "sign", "period", "predicate", "hedge", "assumption") if count(k) < 10]
    if short:
        raise SystemExit(f"fewer than 10 cases for: {', '.join(short)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
