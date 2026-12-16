"""Generate corrupted claims from the hand-written good claims (task T045).

Each output file names a good claim (`base`), the operations that corrupt it (applied by
`tests/support.py:corrupt` to the claim built for that good claim), the rejection code of `claim add`
the claim store must answer with, and the field it must name (the atom and place appear in it).
Every corruption touches one thing only, so that no earlier check of the data model's order
(shape, catalog, argument states, status, document, said_on, segment, quote) fires before the intended one.
The generator is deterministic: the same good claims always give the same files.

Usage: python tools/corrupt_claims.py
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GOOD = ROOT / "tests" / "fixtures" / "claims" / "good"
BAD = ROOT / "tests" / "fixtures" / "claims" / "bad"
DOCUMENTS = ROOT / "tests" / "fixtures" / "documents" / "manifest.json"
CATALOG = ROOT / "src" / "axiomate" / "registry" / "catalog.json"
PER_CODE = 6
STATUSES = ("formal", "formal-with-assumptions", "not-formalizable")

PLACES = {p["id"]: {x["place"]: x for x in p["places"]}
          for p in json.loads(CATALOG.read_text(encoding="utf-8"))["predicates"]}
DOCUMENT_IDS = {e["file"]: e["sha256"] for e in json.loads(DOCUMENTS.read_text(encoding="utf-8"))}


def set_(path, value):
    return {"op": "set", "path": path, "value": value}


def delete(path):
    return {"op": "delete", "path": path}


def swap_digit(text: str) -> str | None:
    for index, char in enumerate(text):
        if char.isdigit():
            return text[:index] + str((int(char) + 1) % 10) + text[index + 1:]
    return None


def atom_of(good: dict, index: int) -> tuple[int, dict]:
    """The atom a corruption of this index works on: spread over the atoms of a formula."""
    atoms = good["claim"]["atoms"]
    i = index % len(atoms)
    return i, atoms[i]


def argument(atom: dict, place: int) -> dict:
    return atom["arguments"].get(str(place), {})


def value_of(atom: dict, place: int):
    return argument(atom, place).get("value")


def required_places(atom: dict) -> list[int]:
    return [n for n, p in PLACES[atom["predicate"]].items() if p["required"]]


# --- schema_invalid ------------------------------------------------------------------------------

def schema_invalid(good: dict, index: int):
    claim = good["claim"]
    i, atom = atom_of(good, index)
    flags = good["flags"]
    place_without_atom = [{"reason": "vague_quantity", "resolved": False, "place": 3}]
    options = [
        ("not_with_two_args", "tree.args", [set_("claim.tree", {"op": "not", "args": [{"atom": 0}, {"atom": 0}]})]),
        ("unknown_key_in_atom", f"atoms[{i}].confidence", [set_(f"claim.atoms[{i}].confidence", 0.9)]),
        ("bad_tense", f"atoms[{i}].tense", [set_(f"claim.atoms[{i}].tense", "yesterday")]),
        ("flag_place_without_atom", "flags[0].place", [set_("claim.flags", place_without_atom)]),
        ("missing_said_on", "said_on", [delete("claim.said_on")]),
        ("unknown_key_in_claim", "confidence", [set_("claim.confidence", "high")]),
        ("span_reversed", "span_end", [set_("claim.span_end", 0)]),
        ("document_id_not_hex", "document_id", [{"op": "set_document_id", "value": "not-a-document-id"}]),
        ("said_on_not_a_date", "said_on", [set_("claim.said_on", "2024-13-45")]),
        ("empty_quote", "quote", [{"op": "set_quote", "value": ""}]),
        ("state_not_known", f"atoms[{i}].arguments.4.state",
         [set_(f"claim.atoms[{i}].arguments.4.state", "maybe")]),
        ("given_without_value", f"atoms[{i}].arguments.1.value", [delete(f"claim.atoms[{i}].arguments.1.value")]),
        ("flag_reason_unknown", "flags[0].reason",
         [set_("claim.flags", [{"reason": "bored", "resolved": False}])]),
        ("assumption_origin_unknown", "assumptions[0].origin",
         [set_("claim.assumptions", [{"statement": "a guess", "origin": "guess"}])]),
        ("status_not_a_status", "status", [{"op": "set_status", "value": "mostly-formal"}]),
        ("place_key_zero", f"atoms[{i}].arguments.0", [set_(f"claim.atoms[{i}].arguments.0", {"state": "absent"})]),
        ("no_atoms", "atoms", [set_("claim.atoms", [])]),
    ]
    if len(claim["atoms"]) > 1:
        options += [
            ("tree_atom_out_of_range", "tree.args[0].atom", [set_("claim.tree.args[0].atom", len(claim["atoms"]))]),
            ("atom_used_twice", "tree", [set_("claim.tree.args[1]", {"atom": 0})]),
        ]
    if any(n for n, a in atom["arguments"].items() if a["state"] == "absent"):
        n = next(n for n, a in atom["arguments"].items() if a["state"] == "absent")
        options.append(("absent_with_value", f"atoms[{i}].arguments.{n}.value",
                        [set_(f"claim.atoms[{i}].arguments.{n}.value", "reported")]))
    del flags
    yield options[index % len(options)]


# --- catalog -------------------------------------------------------------------------------------

def unknown_predicate(good: dict, index: int):
    i, _ = atom_of(good, index)
    names = ["ebitda", "Revenue", "net-income", "gross_margin", "dividends", "free_cash_flow", "revenue "]
    name = names[index % len(names)]
    yield (f"predicate_{name.strip().replace('-', '_').lower()}", f"atoms[{i}].predicate",
           [set_(f"claim.atoms[{i}].predicate", name)])


def unknown_place(good: dict, index: int):
    i, _ = atom_of(good, index)
    kind = index % 4
    place = (8, 9, 12, 20)[index % 4]
    if kind == 3:
        flags, assumptions = good["flags"], good["assumptions"]
        if index % 8 < 4:
            yield (f"flag_place_{place}", f"flags[{len(flags)}].place", [set_("claim.flags", flags + [
                {"reason": "missing_background", "resolved": False, "atom": i, "place": place}])])
        else:
            yield (f"assumption_place_{place}", f"assumptions[{len(assumptions)}].place", [set_(
                "claim.assumptions", assumptions + [
                    {"statement": "an extra place", "origin": "human", "atom": i, "place": place}])])
    else:
        yield (f"place_{place}", f"atoms[{i}].arguments.{place}",
               [set_(f"claim.atoms[{i}].arguments.{place}", {"state": "absent"})])


def missing_place(good: dict, index: int):
    i, atom = atom_of(good, index)
    places = sorted(int(n) for n in atom["arguments"])
    place = places[index % len(places)]
    yield f"place_{place}", f"atoms[{i}].arguments.{place}", [delete(f"claim.atoms[{i}].arguments.{place}")]


def invalid_value(good: dict, index: int):
    i, atom = atom_of(good, index)
    base = f"claim.atoms[{i}].arguments"
    field = lambda n: f"atoms[{i}].arguments.{n}.value"  # noqa: E731
    amount, period, company = value_of(atom, 3), value_of(atom, 2), value_of(atom, 1)
    amount = amount if isinstance(amount, dict) and "low" in amount else None
    period = period if isinstance(period, dict) and "start" in period else None
    company = company if isinstance(company, dict) and "id" in company else None
    options = []
    if amount:
        options += [
            ("low_above_high", field(3),
             [set_(f"{base}.3.value.low", str(Decimal(amount["high"]) + 1))]),
            ("currency_form", field(3),
             [set_(f"{base}.3.value.currency", "USD" if amount["unit"] == "percent" else "dollars")]),
            ("stated_not_a_number", field(3), [set_(f"{base}.3.value.stated", "eleven")]),
            ("scale_unknown", field(3), [set_(f"{base}.3.value.scale", "dozens")]),
            ("precision_unknown", field(3), [set_(f"{base}.3.value.precision", "roughly")]),
            ("unit_not_of_place", field(3), [set_(f"{base}.3.value.unit", "shares")]),
            ("high_a_float", field(3), [set_(f"{base}.3.value.high", 1.5)]),
            ("range_without_range", field(3), [set_(f"{base}.3.value.precision", "range"),
                                               set_(f"{base}.3.value.low", str(Decimal(amount["high"]) - 1))]
             if amount["precision"] == "range" else
             [set_(f"{base}.3.value.low", str(Decimal(amount["high"]) - 1))]),
        ]
    if period:
        options += [
            ("period_end_before_start", field(2), [set_(f"{base}.2.value.end", "1900-01-01")]),
            ("period_impossible_date", field(2), [set_(f"{base}.2.value.end", "2024-02-30")]),
            ("period_label_unknown", field(2), [set_(f"{base}.2.value.fiscal_period", "Q5")]),
            ("period_year_out_of_range", field(2), [set_(f"{base}.2.value.fiscal_year", 1800)]),
            ("period_kind_unknown", field(2), [set_(f"{base}.2.value.kind", "interval")]),
        ]
        if period["start"] != period["end"]:
            options.append(("instant_with_two_dates", field(2), [set_(f"{base}.2.value.kind", "instant")]))
        if period["fiscal_period"] is not None:
            options.append(("label_without_year", field(2), [set_(f"{base}.2.value.fiscal_year", None)]))
    if company:
        options += [
            ("cik_with_letters", field(1), [set_(f"{base}.1.value.id", "00013A8568")]),
            ("cik_too_long", field(1), [set_(f"{base}.1.value.id", "123456789012")]),
            ("scheme_unknown", field(1), [set_(f"{base}.1.value.scheme", "ticker")]),
        ]
    if isinstance(value_of(atom, 4), str):
        options += [("basis_outside_values", field(4), [set_(f"{base}.4.value", "restated")]),
                    ("basis_not_text", field(4), [set_(f"{base}.4.value", 7)])]
    if isinstance(value_of(atom, 5), str):
        options.append(("nature_outside_values", field(5), [set_(f"{base}.5.value", "estimate")]))
    if options:
        yield options[index % len(options)]


def absent_required_place(good: dict, index: int):
    i, atom = atom_of(good, index)
    required = required_places(atom)
    place = required[index % len(required)]
    yield f"place_{place}", f"atoms[{i}].arguments.{place}", [set_(f"claim.atoms[{i}].arguments.{place}", {"state": "absent"})]


# --- argument states -----------------------------------------------------------------------------

def unspecified_without_flag(good: dict, index: int):
    if good["flags"]:
        return
    i, atom = atom_of(good, index)
    required = required_places(atom)
    place = required[index % len(required)]
    other = next(n for n in required if n != place)
    field = f"atoms[{i}].arguments.{place}"
    ops = [set_(f"claim.{field}", {"state": "unspecified"})]
    kind = index % 5
    if kind == 0:
        yield f"place_{place}", field, ops
    elif kind == 1:
        flag = {"reason": "vague_quantity", "resolved": True, "atom": i, "place": place}
        yield f"resolved_flag_place_{place}", field, ops + [set_("claim.flags", [flag])]
    elif kind == 2:
        flag = {"reason": "implicit_scope", "resolved": False, "atom": i, "place": other}
        yield f"flag_on_place_{other}", field, ops + [set_("claim.flags", [flag])]
    elif kind == 3:
        flag = {"reason": "missing_background", "resolved": False, "atom": i}
        yield "flag_without_place", field, ops + [set_("claim.flags", [flag])]
    elif len(good["claim"]["atoms"]) > 1:
        j = (i + 1) % len(good["claim"]["atoms"])
        flag = {"reason": "unresolved_reference", "resolved": False, "atom": j, "place": place}
        yield f"flag_on_atom_{j}", field, ops + [set_("claim.flags", [flag])]


def assumed_without_assumption(good: dict, index: int):
    i, atom = atom_of(good, index)
    assumptions = good["assumptions"]
    covers = {}
    for k, a in enumerate(assumptions):
        covers.setdefault((a.get("atom"), a.get("place")), []).append(k)
    assumed = [(ai, int(n), covers.get((ai, int(n)), [])) for ai, at in enumerate(good["claim"]["atoms"])
               for n, a in at["arguments"].items() if a["state"] == "assumed"]
    own = [(n, ks) for ai, n, ks in assumed if ai == i and len(ks) == 1]
    kind = index % 4
    if kind == 0:
        place = next((int(n) for n, a in atom["arguments"].items() if a["state"] == "given" and (i, int(n)) not in covers), None)
        if place is not None:
            yield (f"given_made_assumed_place_{place}", f"atoms[{i}].arguments.{place}",
                   [set_(f"claim.atoms[{i}].arguments.{place}.state", "assumed")])
    elif own:
        place, (k,) = own[0]
        field = f"atoms[{i}].arguments.{place}"
        if kind == 1:
            yield f"assumption_{k}_removed", field, [delete(f"claim.assumptions[{k}]")]
        elif kind == 2:
            yield f"assumption_{k}_on_place_1", field, [set_(f"claim.assumptions[{k}].place", 1)]
        else:
            yield f"assumption_{k}_without_place", field, [delete(f"claim.assumptions[{k}].place")]


# --- status, document, said_on ---------------------------------------------------------------------

def status_mismatch(good: dict, index: int):
    expected = good["expected_status"]
    wrong = [s for s in STATUSES if s != expected]
    kind = index % 4
    if kind < 2:
        yield "status_" + wrong[kind].replace("-", "_"), "status", [{"op": "set_status", "value": wrong[kind]}]
    elif expected != "not-formalizable":
        i, _ = atom_of(good, index)
        if kind == 2:
            flag = {"reason": "missing_background", "resolved": False, "atom": i, "place": 1}
            yield "unresolved_flag_added", "status", [set_("claim.flags", good["flags"] + [flag])]
        elif expected == "formal":
            yield "assumption_added", "status", [set_("claim.assumptions", [
                {"statement": "an extra assumption", "origin": "model"}])]


def document_not_found(good: dict, index: int):
    real = DOCUMENT_IDS[good["document"]]
    options = [
        ("sequence_id", format(index + 1, "064x")),
        ("last_digit_changed", real[:-1] + ("0" if real[-1] != "0" else "1")),
        ("all_zeros", "0" * 64),
        ("all_f", "f" * 64),
        ("first_digit_changed", ("a" if real[0] != "a" else "b") + real[1:]),
        ("reversed_id", real[::-1]),
    ]
    suffix, value = options[index % len(options)]
    yield "id_" + suffix, "document_id", [{"op": "set_document_id", "value": value}]


def said_on_mismatch(good: dict, index: int):
    days = (1, -1, 30, -30, 365, -7, 3, -365)[index % 8]
    said = date.fromisoformat(good["claim"]["said_on"]) + timedelta(days=days)
    yield f"said_on_{'plus' if days > 0 else 'minus'}_{abs(days)}_days", "said_on", [set_("claim.said_on", said.isoformat())]


# --- spans -----------------------------------------------------------------------------------------

def other_spans(claim: dict):
    """(path of the span, field the store names) of every cue, trigger, argument span and span value."""
    found = []

    def walk(node, path):
        if "cue" in node:
            found.append((f"{path}.cue", f"{path}.cue"))
        for k, arg in enumerate(node.get("args", [])):
            walk(arg, f"{path}.args[{k}]")

    walk(claim["tree"], "tree")
    for i, atom in enumerate(claim["atoms"]):
        if "trigger" in atom:
            found.append((f"atoms[{i}].trigger", f"atoms[{i}].trigger"))
        for n, arg in atom["arguments"].items():
            if "span" in arg:
                found.append((f"atoms[{i}].arguments.{n}.span", f"atoms[{i}].arguments.{n}.span"))
            value = arg.get("value")
            if isinstance(value, dict) and set(value) == {"span"}:
                found.append((f"atoms[{i}].arguments.{n}.value.span", f"atoms[{i}].arguments.{n}.value"))
    return found


def span_outside_segment(good: dict, index: int):
    if index % 2 == 0:
        by = 1 + 7 * index
        yield f"span_runs_{by}_past_segment", "span_end", [{"op": "extend_past_segment", "by": by}]
    else:
        spans = other_spans(good["claim"])
        if spans:
            path, field = spans[(index // 2) % len(spans)]
            yield ("other_span_" + path.replace("[", "_").replace("]", "").replace(".", "_"), field,
                   [{"op": "span_past_segment", "path": path}])


def span_mismatch(good: dict, index: int):
    quote = good["quote"]
    kind = index % 5
    if kind == 0:
        altered = swap_digit(quote)
        if altered is not None:
            yield "quote_digit_changed", "quote", [{"op": "set_quote", "value": altered}]
    elif kind == 1:
        yield "quote_truncated", "quote", [{"op": "set_quote", "value": quote[:-3]}]
    elif kind == 2:
        yield "quote_uppercased", "quote", [{"op": "set_quote", "value": quote.upper()}]
    elif kind == 3:
        yield "quote_extended", "quote", [{"op": "set_quote", "value": quote + " and more"}]
    else:
        yield "quote_first_word_dropped", "quote", [{"op": "set_quote", "value": quote.split(" ", 1)[1]}]


FUNCTIONS = {
    "schema_invalid": schema_invalid, "unknown_predicate": unknown_predicate, "unknown_place": unknown_place,
    "missing_place": missing_place, "invalid_value": invalid_value,
    "unspecified_without_flag": unspecified_without_flag, "assumed_without_assumption": assumed_without_assumption,
    "absent_required_place": absent_required_place, "status_mismatch": status_mismatch,
    "document_not_found": document_not_found, "said_on_mismatch": said_on_mismatch,
    "span_outside_segment": span_outside_segment, "span_mismatch": span_mismatch,
}
CODES = list(FUNCTIONS)


def variants(code: str, good: dict, index: int):
    """Yield (suffix, field, operations) for one good claim and one rejection code; `index` picks the
    kind of corruption and the atom it works on."""
    yield from FUNCTIONS[code](good, index)


def main() -> int:
    goods = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(GOOD.glob("*.json"))]
    BAD.mkdir(parents=True, exist_ok=True)
    for old in BAD.glob("*.json"):
        old.unlink()
    for code in CODES:
        made, used = 0, set()
        for index in range(PER_CODE):
            for step in range(len(goods)):
                good = goods[(index * 11 + CODES.index(code) * 5 + step) % len(goods)]
                chosen = next(iter(variants(code, good, index)), None)
                if chosen is None or (good["name"], chosen[0]) in used:
                    continue
                suffix, field, operations = chosen
                used.add((good["name"], suffix))
                name = f"{code}__{good['name']}__{suffix}"
                out = {"name": name, "base": good["name"], "expected_error": code,
                       "expected_field": field, "operations": operations}
                (BAD / f"{name}.json").write_text(
                    json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                made += 1
                break
        if made < PER_CODE:
            raise SystemExit(f"only {made} corrupted claims for {code}")
        print(code, made)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
