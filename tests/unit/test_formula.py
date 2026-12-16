"""The formula model: tree, atoms, arguments, flags, assumptions and canonical form
(spec 001, data model: claim, atom, argument, flag, assumption; plan decisions 9, 10)."""
from __future__ import annotations

import copy

import pytest

from axiomate.claims.formula import canonical, check_catalog, check_states, parse_claim, predicates
from axiomate.claims.values import canonical_json
from axiomate.errors import AxiomateError
from axiomate.registry.registry import load_catalog

CATALOG = load_catalog()
DOC = "a" * 64


def _atom(predicate="net_income", **change):
    atom = {
        "predicate": predicate, "tense": "none",
        "arguments": {
            "1": {"state": "given", "value": {"scheme": "cik", "id": "0001701605"}},
            "2": {"state": "given", "value": {"kind": "duration", "fiscal_year": 2024, "fiscal_period": "Q1",
                                             "start": "2024-01-01", "end": "2024-03-31"}},
            "3": {"state": "given", "value": {"precision": "exact", "low": "4300000", "high": "4300000",
                                             "stated": "4.3", "scale": "millions", "unit": "currency",
                                             "currency": "USD"}, "span": [20, 32]},
            "4": {"state": "given", "value": "reported"},
            "5": {"state": "given", "value": "actual"},
            "6": {"state": "absent"},
        },
    }
    atom.update(change)
    return atom


def _claim(**change):
    claim = {"document_id": DOC, "span_start": 10, "span_end": 60, "quote": "x" * 50, "said_on": "2024-05-08",
             "tree": {"atom": 0}, "atoms": [_atom()], "flags": [], "assumptions": []}
    claim.update(change)
    return claim


def _two_atoms(op="and", **change):
    base = {"tree": {"op": op, "args": [{"atom": 0}, {"atom": 1}]}, "atoms": [_atom(), _atom("revenue")]}
    base.update(change)
    return _claim(**base)


def _error(data, *steps):
    with pytest.raises(AxiomateError) as caught:
        claim = parse_claim(data)
        for step in steps:
            claim = step(claim, CATALOG) or claim
    return caught.value


# --- tree ------------------------------------------------------------------

def test_single_atom_is_a_formula():
    claim = parse_claim(_claim())
    assert claim.atoms[0].predicate == "net_income"
    assert claim.atoms[0].arguments[3].state == "given"
    assert claim.atoms[0].arguments[3].span == (20, 32)


@pytest.mark.parametrize("tree", [
    {"op": "not", "args": [{"atom": 0}]},
    {"op": "not", "cue": [12, 15], "args": [{"atom": 0}]},
    {"op": "not", "args": [{"op": "not", "args": [{"atom": 0}]}]},
])
def test_not_takes_one_argument(tree):
    parse_claim(_claim(tree=tree))


@pytest.mark.parametrize("op", ["and", "or", "implies", "iff"])
def test_binary_connectives(op):
    parse_claim(_two_atoms(op))


def test_and_and_or_take_more_than_two():
    atoms = [_atom(), _atom("revenue"), _atom("operating_cash_flow")]
    for op in ("and", "or"):
        parse_claim(_claim(tree={"op": op, "args": [{"atom": 0}, {"atom": 1}, {"atom": 2}]}, atoms=atoms))


@pytest.mark.parametrize("tree", [
    {"op": "not", "args": [{"atom": 0}, {"atom": 1}]},                   # not takes one
    {"op": "and", "args": [{"atom": 0}]},                                # and takes two or more
    {"op": "implies", "args": [{"atom": 0}, {"atom": 1}, {"atom": 0}]},  # implies takes two
    {"op": "iff", "args": [{"atom": 0}]},
    {"op": "xor", "args": [{"atom": 0}, {"atom": 1}]},
    {"op": "and", "args": [{"atom": 0}, {"atom": 0}]},                   # atom 1 unused, atom 0 twice
    {"op": "and", "args": [{"atom": 0}, {"atom": 2}]},                   # no atom 2
    {"op": "and", "args": [{"atom": 0}, {"atom": "1"}]},
    {"op": "and", "args": [{"atom": 0}, {"atom": 1, "op": "not"}]},
    {"op": "and", "cue": [5, 5], "args": [{"atom": 0}, {"atom": 1}]},    # empty cue span
    {"op": "and", "args": [{"atom": 0}, {"atom": 1}], "extra": 1},
    {"atom": 0},                                                         # atom 1 unused
    [{"atom": 0}],
])
def test_malformed_trees_are_refused(tree):
    error = _error(_two_atoms(tree=tree))
    assert error.code == "schema_invalid"
    assert error.field.startswith("tree")


def test_every_atom_must_be_used():
    error = _error(_claim(atoms=[_atom(), _atom("revenue")]))
    assert (error.code, error.field) == ("schema_invalid", "tree")


# --- shape of the claim ----------------------------------------------------

@pytest.mark.parametrize("change, field", [
    ({"document_id": "abc"}, "document_id"),
    ({"span_start": -1}, "span_start"),
    ({"span_end": 10}, "span_end"),
    ({"quote": ""}, "quote"),
    ({"said_on": "2024-02-30"}, "said_on"),
    ({"atoms": []}, "atoms"),
    ({"colour": "red"}, "colour"),
    ({"status": "true"}, "status"),
    ({"segment_index": -1}, "segment_index"),
])
def test_claim_fields_are_checked(change, field):
    error = _error(_claim(**change))
    assert (error.code, error.field) == ("schema_invalid", field)


@pytest.mark.parametrize("key", ["document_id", "span_start", "span_end", "quote", "said_on", "tree", "atoms"])
def test_claim_fields_are_required(key):
    data = _claim()
    del data[key]
    error = _error(data)
    assert (error.code, error.field) == ("schema_invalid", key)


def test_a_claim_must_be_an_object():
    assert _error(["not", "a", "claim"]).code == "schema_invalid"


@pytest.mark.parametrize("change, field", [
    ({"tense": "pluperfect"}, "atoms[0].tense"),
    ({"trigger": [9, 3]}, "atoms[0].trigger"),
    ({"predicate": 7}, "atoms[0].predicate"),
    ({"colour": "red"}, "atoms[0].colour"),
])
def test_atom_fields_are_checked(change, field):
    error = _error(_claim(atoms=[_atom(**change)]))
    assert (error.code, error.field) == ("schema_invalid", field)


@pytest.mark.parametrize("argument, field", [
    ({"state": "known", "value": "reported"}, "atoms[0].arguments.4.state"),
    ({"state": "given"}, "atoms[0].arguments.4.value"),                     # given needs a value
    ({"state": "assumed"}, "atoms[0].arguments.4.value"),
    ({"state": "unspecified", "value": "reported"}, "atoms[0].arguments.4.value"),
    ({"state": "absent", "value": "reported"}, "atoms[0].arguments.4.value"),
    ({"state": "unspecified", "span": [20, 30]}, "atoms[0].arguments.4.span"),
    ({"state": "given", "value": "reported", "span": [30, 20]}, "atoms[0].arguments.4.span"),
])
def test_argument_shape_is_checked(argument, field):
    atom = _atom()
    atom["arguments"]["4"] = argument
    error = _error(_claim(atoms=[atom]))
    assert (error.code, error.field) == ("schema_invalid", field)


@pytest.mark.parametrize("key", ["0", "01", "x", "-1"])
def test_places_are_numbered_keys(key):
    atom = _atom()
    atom["arguments"][key] = {"state": "absent"}
    assert _error(_claim(atoms=[atom])).code == "schema_invalid"


@pytest.mark.parametrize("flag, field", [
    ({"reason": "guesswork", "resolved": False}, "flags[0].reason"),
    ({"reason": "vague_quantity"}, "flags[0].resolved"),
    ({"reason": "vague_quantity", "resolved": "no"}, "flags[0].resolved"),
    ({"reason": "vague_quantity", "resolved": False, "atom": 3}, "flags[0].atom"),
    ({"reason": "vague_quantity", "resolved": False, "place": 3}, "flags[0].place"),   # place needs its atom
])
def test_flags_are_checked(flag, field):
    error = _error(_claim(flags=[flag]))
    assert (error.code, error.field) == ("schema_invalid", field)


@pytest.mark.parametrize("assumption, field", [
    ({"statement": "", "origin": "human"}, "assumptions[0].statement"),
    ({"statement": "s", "origin": "oracle"}, "assumptions[0].origin"),
    ({"statement": "s", "origin": "human", "atom": 1}, "assumptions[0].atom"),
])
def test_assumptions_are_checked(assumption, field):
    error = _error(_claim(assumptions=[assumption]))
    assert (error.code, error.field) == ("schema_invalid", field)


# --- against the catalog ---------------------------------------------------

def test_unknown_predicate():
    error = _error(_claim(atoms=[_atom("profit")]), check_catalog)
    assert (error.code, error.field) == ("unknown_predicate", "atoms[0].predicate")


def test_unknown_place():
    atom = _atom()
    atom["arguments"]["9"] = {"state": "absent"}
    error = _error(_claim(atoms=[atom]), check_catalog)
    assert (error.code, error.field) == ("unknown_place", "atoms[0].arguments.9")


def test_unknown_place_in_a_flag():
    flag = {"reason": "vague_quantity", "resolved": True, "atom": 0, "place": 9}
    error = _error(_claim(flags=[flag]), check_catalog)
    assert (error.code, error.field) == ("unknown_place", "flags[0].place")


def test_every_place_needs_an_argument():
    atom = _atom()
    del atom["arguments"]["6"]
    error = _error(_claim(atoms=[atom]), check_catalog)
    assert (error.code, error.field) == ("missing_place", "atoms[0].arguments.6")


def test_absent_only_for_places_that_are_not_required():
    atom = _atom()
    atom["arguments"]["4"] = {"state": "absent"}
    error = _error(_claim(atoms=[atom]), check_catalog)
    assert (error.code, error.field) == ("absent_required_place", "atoms[0].arguments.4")


@pytest.mark.parametrize("place, value", [
    ("1", {"scheme": "lei", "id": "1"}),
    ("2", {"kind": "duration", "fiscal_year": 2024, "fiscal_period": "Q1", "start": "2024-04-01",
           "end": "2024-03-31"}),
    ("3", {"precision": "exact", "low": "1", "high": "2", "stated": "1", "scale": "units", "unit": "currency",
           "currency": "USD"}),
    ("4", "estimated"),
])
def test_values_are_checked_against_their_place(place, value):
    atom = _atom()
    atom["arguments"][place] = {"state": "given", "value": value}
    error = _error(_claim(atoms=[atom]), check_catalog)
    assert (error.code, error.field) == ("invalid_value", f"atoms[0].arguments.{place}.value")


def test_errors_name_the_atom():
    second = _atom("revenue")
    second["arguments"]["5"] = {"state": "given", "value": "rumour"}
    error = _error(_two_atoms(atoms=[_atom(), second]), check_catalog)
    assert (error.code, error.field) == ("invalid_value", "atoms[1].arguments.5.value")


def test_check_catalog_gives_canonical_values():
    atom = _atom()
    atom["arguments"]["1"]["value"] = {"scheme": "cik", "id": "1701605"}
    atom["arguments"]["3"]["value"]["stated"] = "4.30"
    claim = check_catalog(parse_claim(_claim(atoms=[atom])), CATALOG)
    assert claim.atoms[0].arguments[1].value == {"scheme": "cik", "id": "0001701605"}
    assert claim.atoms[0].arguments[3].value["stated"] == "4.3"


# --- argument states -------------------------------------------------------

def test_unspecified_required_place_needs_an_unresolved_flag():
    atom = _atom()
    atom["arguments"]["2"] = {"state": "unspecified"}
    data = _claim(atoms=[atom])
    error = _error(data, check_catalog, check_states)
    assert (error.code, error.field) == ("unspecified_without_flag", "atoms[0].arguments.2")
    for flag in ({"reason": "underspecified_time", "resolved": True, "atom": 0, "place": 2},
                 {"reason": "underspecified_time", "resolved": False, "atom": 0, "place": 3},
                 {"reason": "underspecified_time", "resolved": False}):
        error = _error({**data, "flags": [flag]}, check_catalog, check_states)
        assert error.code == "unspecified_without_flag"
    flag = {"reason": "underspecified_time", "resolved": False, "atom": 0, "place": 2}
    check_states(check_catalog(parse_claim({**data, "flags": [flag]}), CATALOG), CATALOG)


def test_unspecified_optional_place_needs_no_flag():
    atom = _atom()
    atom["arguments"]["6"] = {"state": "unspecified"}
    check_states(check_catalog(parse_claim(_claim(atoms=[atom])), CATALOG), CATALOG)


def test_assumed_place_needs_an_assumption_naming_it():
    atom = _atom()
    atom["arguments"]["1"] = {"state": "assumed", "value": {"scheme": "cik", "id": "0001701605"}}
    data = _claim(atoms=[atom])
    error = _error(data, check_catalog, check_states)
    assert (error.code, error.field) == ("assumed_without_assumption", "atoms[0].arguments.1")
    other = {"statement": "the publisher", "origin": "context_store", "atom": 0, "place": 2}
    assert _error({**data, "assumptions": [other]}, check_catalog, check_states).code == "assumed_without_assumption"
    right = {"statement": "the publisher", "origin": "context_store", "atom": 0, "place": 1}
    check_states(check_catalog(parse_claim({**data, "assumptions": [right]}), CATALOG), CATALOG)


# --- canonical form and identity ------------------------------------------

def _full():
    first = _atom(trigger=[12, 22])
    second = _atom("revenue")
    second["arguments"]["2"] = {"state": "unspecified"}
    second["arguments"]["1"] = {"state": "assumed", "value": {"scheme": "cik", "id": "0001701605"}}
    return _two_atoms(
        "implies", tree={"op": "implies", "cue": [10, 12], "args": [{"atom": 0}, {"op": "not", "args": [{"atom": 1}]}]},
        atoms=[first, second],
        flags=[{"reason": "underspecified_time", "resolved": False, "atom": 1, "place": 2, "note": "no year"},
               {"reason": "hedged_or_conditional", "resolved": True}],
        assumptions=[{"statement": "the publisher", "origin": "context_store", "atom": 1, "place": 1}])


def test_canonical_form_round_trips():
    data = _full()
    claim = check_catalog(parse_claim(copy.deepcopy(data)), CATALOG)
    check_states(claim, CATALOG)
    form = canonical(claim)
    assert form == data
    assert canonical(parse_claim(form)) == form
    assert canonical_json(form) == canonical_json(data)


def test_canonical_form_leaves_out_what_was_not_given():
    form = canonical(parse_claim(_claim()))
    assert "trigger" not in form["atoms"][0]
    assert form["atoms"][0]["arguments"]["6"] == {"state": "absent"}
    assert "status" not in form and "segment_index" not in form and "catalog_version" not in form
    assert form["flags"] == [] and form["assumptions"] == []


def test_flags_and_assumptions_default_to_empty():
    data = _claim()
    del data["flags"], data["assumptions"]
    form = canonical(parse_claim(data))
    assert form["flags"] == [] and form["assumptions"] == []


def test_predicates_are_sorted_and_distinct():
    atoms = [_atom("revenue"), _atom("net_income"), _atom("revenue")]
    claim = parse_claim(_claim(tree={"op": "or", "args": [{"atom": 0}, {"atom": 1}, {"atom": 2}]}, atoms=atoms))
    assert predicates(claim) == ["net_income", "revenue"]
