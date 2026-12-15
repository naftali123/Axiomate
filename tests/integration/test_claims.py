"""Story 2 acceptance scenarios and the stage-5 verification checks on the generic store
(spec 001, task T046; data model: argument rules, identity, order of checks)."""
import copy
import json
import sqlite3

import pytest

import support
from axiomate.claims.query import get_claim
from axiomate.claims.submit import submit
from axiomate.cli import main
from axiomate.errors import AxiomateError

GOOD = [support.load(p) for p in support.GOOD]
BAD = [support.load(p) for p in support.BAD]
# Every code `claim add` can answer for a single claim file (contracts/cli.md).
CODES = {"schema_invalid", "unknown_predicate", "unknown_place", "missing_place", "invalid_value",
         "unspecified_without_flag", "assumed_without_assumption", "absent_required_place", "status_mismatch",
         "document_not_found", "said_on_mismatch", "span_outside_segment", "span_mismatch"}
TABLES = ("claim", "atom", "argument", "flag", "assumption")
DERIVED = ("claim_id", "version", "status", "segment_index", "catalog_version")


def count(conn, table="claim"):
    return conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


def rejected(conn, claim, **options) -> AxiomateError:
    with pytest.raises(AxiomateError) as raised:
        submit(conn, claim, **options)
    return raised.value


def claim_of(conn, name):
    return support.submission(conn, support.good(name))


def as_submitted(stored: dict) -> dict:
    """A retrieved claim without what the store works out."""
    return {k: v for k, v in stored.items() if k not in DERIVED}


# Scenario 1 and verification: good claims are accepted, 100%, with the expected status.
@pytest.mark.parametrize("fixture", GOOD, ids=[g["name"] for g in GOOD])
def test_every_good_claim_is_stored_with_its_status(filings, fixture):
    claim = support.submission(filings, fixture)
    result = submit(filings, claim)
    assert result.created is True and result.version == 1 and len(result.claim_id) == 64
    assert result.status == fixture["expected_status"]
    stored = get_claim(filings, result.claim_id)
    assert stored["status"] == fixture["expected_status"]
    assert stored["catalog_version"] == "1" and stored["segment_index"] == claim["segment_index"]
    text = filings.execute("SELECT canonical_text FROM document WHERE id = ?", (stored["document_id"],)).fetchone()[0]
    assert text[stored["span_start"]:stored["span_end"]] == stored["quote"] == fixture["quote"]


# Scenario 7 and SC-007: every claim comes back exactly as submitted.
@pytest.mark.parametrize("fixture", GOOD, ids=[g["name"] for g in GOOD])
def test_every_good_claim_round_trips(filings, fixture):
    claim = support.submission(filings, fixture)
    submitted = {k: v for k, v in copy.deepcopy(claim).items() if k not in DERIVED}
    result = submit(filings, claim)
    assert as_submitted(get_claim(filings, result.claim_id)) == submitted


def test_at_least_ten_good_claims_have_connectives():
    assert sum("op" in g["claim"]["tree"] for g in GOOD) >= 10


def test_status_segment_and_catalog_version_may_be_left_to_the_store(filings):
    claim = claim_of(filings, "everi_2024q1_revenue")
    expected_index = claim.pop("segment_index")
    del claim["status"]
    result = submit(filings, claim)
    assert result.status == "formal"
    stored = get_claim(filings, result.claim_id)
    assert stored["segment_index"] == expected_index and stored["catalog_version"] == "1"


def test_a_catalog_version_given_must_be_the_current_one(filings):
    claim = claim_of(filings, "everi_2024q1_revenue")
    submit(filings, dict(claim, catalog_version="1"))
    error = rejected(filings, dict(claim_of(filings, "everi_2024q1_net_income"), catalog_version="0"))
    assert (error.code, error.field) == ("schema_invalid", "catalog_version")


# Verification: bad claims are rejected with the expected code, 100% (SC-004).
@pytest.mark.parametrize("fixture", BAD, ids=[b["name"] for b in BAD])
def test_every_corrupted_claim_is_rejected_with_its_code(filings, fixture):
    claim = support.corrupt(filings, claim_of(filings, fixture["base"]), fixture["operations"])
    error = rejected(filings, claim)
    assert (error.code, error.field) == (fixture["expected_error"], fixture["expected_field"])
    assert all(count(filings, table) == 0 for table in TABLES)


def test_every_code_has_at_least_five_corrupted_claims():
    per_code = {}
    for fixture in BAD:
        per_code[fixture["expected_error"]] = per_code.get(fixture["expected_error"], 0) + 1
    assert set(per_code) == CODES
    assert all(n >= 5 for n in per_code.values())


# Scenario 2: a quote or another span that is not in the stored text at its address.
def test_quote_that_differs_from_the_text_at_its_address_is_rejected(filings):
    claim = claim_of(filings, "everi_2024q1_revenue")
    claim["quote"] = claim["quote"].replace("189.3", "198.3")
    error = rejected(filings, claim)
    assert (error.code, error.field) == ("span_mismatch", "quote")


def test_named_segment_must_hold_the_span(filings):
    claim = claim_of(filings, "everi_2024q1_revenue")
    claim["segment_index"] += 1
    error = rejected(filings, claim)
    assert (error.code, error.field) == ("span_outside_segment", "segment_index")
    claim["segment_index"] = 10**6
    assert rejected(filings, claim).code == "span_outside_segment"


def test_span_running_over_two_sentences_is_rejected(filings):
    claim = claim_of(filings, "everi_2024q1_revenue")
    del claim["segment_index"]
    text = filings.execute("SELECT canonical_text FROM document WHERE id = ?", (claim["document_id"],)).fetchone()[0]
    seg_end = filings.execute("SELECT end FROM segment WHERE document_id = ? AND start <= ? AND end >= ?",
                              (claim["document_id"], claim["span_start"], claim["span_end"])).fetchone()[0]
    claim["span_end"] = seg_end + 12
    claim["quote"] = text[claim["span_start"]:claim["span_end"]]
    assert rejected(filings, claim).code == "span_outside_segment"


@pytest.mark.parametrize("path", [
    "tree.cue", "atoms[0].trigger", "atoms[0].arguments.3.span", "atoms[1].arguments.3.span"])
def test_every_other_span_must_lie_in_the_claim_segment(filings, path):
    claim = support.corrupt(filings, claim_of(filings, "everi_2023q1_pro_forma"),
                            [{"op": "span_past_segment", "path": path}])
    error = rejected(filings, claim)
    assert (error.code, error.field) == ("span_outside_segment", path)


def test_a_text_value_must_lie_in_the_claim_segment(filings):
    claim = support.corrupt(filings, claim_of(filings, "geospace_fy2021q3_rental_revenue"),
                            [{"op": "span_past_segment", "path": "atoms[0].arguments.7.value.span"}])
    error = rejected(filings, claim)
    assert (error.code, error.field) == ("span_outside_segment", "atoms[0].arguments.7.value")


# Scenario 3: a predicate, place or value outside the catalog, naming the atom and place.
def test_unknown_predicate_names_the_atom(filings):
    claim = claim_of(filings, "everi_2023q1_pro_forma")
    claim["atoms"][1]["predicate"] = "ebitda"
    error = rejected(filings, claim)
    assert (error.code, error.field) == ("unknown_predicate", "atoms[1].predicate")


def test_unknown_place_names_the_atom_and_place(filings):
    claim = claim_of(filings, "everi_2024q1_revenue")
    claim["atoms"][0]["arguments"]["7"] = {"state": "absent"}
    error = rejected(filings, claim)
    assert (error.code, error.field) == ("unknown_place", "atoms[0].arguments.7")


def test_wrong_value_type_names_the_atom_and_place(filings):
    claim = claim_of(filings, "everi_2023q1_pro_forma")
    claim["atoms"][1]["arguments"]["2"]["value"] = "the first quarter"
    error = rejected(filings, claim)
    assert (error.code, error.field) == ("invalid_value", "atoms[1].arguments.2.value")


def test_missing_place_is_named(filings):
    claim = claim_of(filings, "everi_2024q1_revenue")
    del claim["atoms"][0]["arguments"]["5"]
    error = rejected(filings, claim)
    assert (error.code, error.field) == ("missing_place", "atoms[0].arguments.5")
    assert count(filings) == 0


def test_absent_required_place_is_named(filings):
    claim = claim_of(filings, "everi_2024q1_revenue")
    claim["atoms"][0]["arguments"]["4"] = {"state": "absent"}
    error = rejected(filings, claim)
    assert (error.code, error.field) == ("absent_required_place", "atoms[0].arguments.4")


# Scenario 4: a required place left unspecified with no flag.
def test_unspecified_required_place_without_a_flag_is_rejected(filings):
    claim = claim_of(filings, "everi_2024q1_revenue_reason")
    claim["flags"] = []
    claim["status"] = "formal-with-assumptions"
    error = rejected(filings, claim)
    assert (error.code, error.field) == ("unspecified_without_flag", "atoms[0].arguments.3")


def test_unformalizable_claim_keeps_its_flag_and_unspecified_place(filings):
    result = submit(filings, claim_of(filings, "everi_2024q1_revenue_reason"))
    stored = get_claim(filings, result.claim_id)
    assert stored["status"] == "not-formalizable"
    assert stored["atoms"][0]["arguments"]["3"] == {"state": "unspecified"}
    assert stored["flags"] == [{"reason": "vague_quantity", "atom": 0, "place": 3, "resolved": False,
                                "note": "A decline is stated without an amount."}]


def test_status_given_must_be_the_derived_one(filings):
    claim = claim_of(filings, "everi_2024q1_revenue")
    claim["status"] = "not-formalizable"
    error = rejected(filings, claim)
    assert (error.code, error.field) == ("status_mismatch", "status")


# Scenario 5: a correction makes a new version and keeps the old one.
def test_correction_creates_a_new_version_and_keeps_the_earlier_one(filings):
    claim = claim_of(filings, "everi_2024q1_revenue")
    first = submit(filings, claim)
    corrected = copy.deepcopy(claim)
    corrected["atoms"][0]["arguments"]["4"] = {"state": "assumed", "value": "adjusted"}
    corrected["assumptions"] = [{"statement": "The figure is on an adjusted basis", "atom": 0, "place": 4,
                                 "origin": "human"}]
    corrected["status"] = "formal-with-assumptions"
    second = submit(filings, corrected, supersedes=first.claim_id)
    assert (second.claim_id, second.version, second.created) == (first.claim_id, 2, True)
    latest = get_claim(filings, first.claim_id)
    assert latest["version"] == 2 and latest["atoms"][0]["arguments"]["4"]["value"] == "adjusted"
    old = get_claim(filings, first.claim_id, version=1)
    assert old["atoms"][0]["arguments"]["4"] == {"state": "given", "value": "reported"}
    assert old["status"] == "formal" and old["assumptions"] == []
    assert count(filings) == 2 and count(filings, "atom") == 2 and count(filings, "argument") == 12


def test_correction_keeps_its_id_even_when_span_and_predicate_change(filings):
    first = submit(filings, claim_of(filings, "everi_2024q1_revenue"))
    second = submit(filings, claim_of(filings, "everi_2024q1_net_income"), supersedes=first.claim_id)
    assert second.claim_id == first.claim_id and second.version == 2
    assert get_claim(filings, first.claim_id)["atoms"][0]["predicate"] == "net_income"


def test_correcting_a_claim_that_does_not_exist_is_not_found(filings):
    error = rejected(filings, claim_of(filings, "everi_2024q1_revenue"), supersedes="f" * 64)
    assert (error.code, error.field) == ("not_found", "supersedes")


def test_same_claim_twice_is_stored_once(filings):
    claim = claim_of(filings, "everi_2024q1_revenue_change")
    first = submit(filings, claim)
    again = submit(filings, claim)
    assert (again.claim_id, again.version, again.created) == (first.claim_id, 1, False)
    assert count(filings) == 1 and count(filings, "assumption") == 2
    same = submit(filings, claim, supersedes=first.claim_id)
    assert same.version == 1 and same.created is False


def test_different_claim_at_the_same_address_needs_supersedes(filings):
    claim = claim_of(filings, "everi_2024q1_revenue")
    submit(filings, claim)
    changed = copy.deepcopy(claim)
    changed["atoms"][0]["arguments"]["5"]["value"] = "guidance"
    error = rejected(filings, changed)
    assert error.code == "claim_exists"
    assert count(filings) == 1


def test_identity_hashes_document_span_and_sorted_predicates(filings):
    import hashlib
    claim = claim_of(filings, "everi_2023q1_pro_forma")
    result = submit(filings, claim)
    key = f"{claim['document_id']}:{claim['span_start']}:{claim['span_end']}:net_income,revenue"
    assert result.claim_id == hashlib.sha256(key.encode("utf-8")).hexdigest()


def test_the_same_predicates_in_another_order_are_the_same_claim(filings):
    claim = claim_of(filings, "everi_2023q1_pro_forma")
    submit(filings, claim)
    swapped = copy.deepcopy(claim)
    swapped["atoms"].reverse()
    assert rejected(filings, swapped).code == "claim_exists"


# Scenario 6: what is not literally in the span is a named assumption.
def test_assumption_is_stored_with_its_origin_and_sets_the_status(filings):
    claim = claim_of(filings, "southalabama_2000_q1_net_income")
    del claim["status"]
    result = submit(filings, claim)
    assert result.status == "formal-with-assumptions"
    stored = get_claim(filings, result.claim_id)["assumptions"]
    assert [(a["atom"], a["place"], a["origin"]) for a in stored] == [(0, 2, "human"), (0, 3, "human")]
    assert all(a["statement"] for a in stored)


def test_assumed_place_without_an_assumption_is_rejected(filings):
    claim = claim_of(filings, "southalabama_2000_q1_net_income")
    claim["assumptions"] = claim["assumptions"][:1]
    error = rejected(filings, claim)
    assert (error.code, error.field) == ("assumed_without_assumption", "atoms[0].arguments.3")


# Order of checks (data model): the first failure is the one reported.
def test_checks_run_in_the_order_of_the_data_model(filings):
    claim = claim_of(filings, "everi_2024q1_revenue")
    claim["quote"] = "not in the text"                                  # span check, last
    claim["said_on"] = "1999-01-01"                                     # said_on
    claim["document_id"] = "f" * 64                                     # document
    claim["status"] = "not-formalizable"                                # status
    claim["atoms"][0]["arguments"]["4"] = {"state": "assumed", "value": "reported"}   # argument states
    claim["atoms"][0]["arguments"]["5"]["value"] = "rumour"             # catalog
    claim["tree"] = {"op": "not", "args": []}                           # shape, first
    expected = ["schema_invalid", "invalid_value", "assumed_without_assumption", "status_mismatch",
                "document_not_found", "said_on_mismatch", "span_mismatch"]
    repairs = [
        lambda c: c.update(tree={"atom": 0}),
        lambda c: c["atoms"][0]["arguments"]["5"].update(value="actual"),
        lambda c: c["atoms"][0]["arguments"].update({"4": {"state": "given", "value": "reported"}}),
        lambda c: c.update(status="formal"),
        lambda c: c.update(document_id=support.document_ids()["everi_2024q1_10q.html"]),
        lambda c: c.update(said_on="2024-05-08"),
    ]
    for code, repair in zip(expected, repairs + [None]):
        assert rejected(filings, claim).code == code
        if repair:
            repair(claim)


def test_stored_claims_cannot_be_altered(filings):
    submit(filings, claim_of(filings, "everi_2024q1_revenue_reason"))
    for statement in ("UPDATE claim SET quote = 'x'", "DELETE FROM claim", "UPDATE atom SET predicate = 'x'",
                      "DELETE FROM atom", "UPDATE argument SET state = 'absent'", "DELETE FROM argument",
                      "UPDATE flag SET resolved = 1", "DELETE FROM flag", "UPDATE assumption SET origin = 'model'",
                      "DELETE FROM assumption"):
        with pytest.raises(sqlite3.DatabaseError, match="immutable"):
            filings.execute(statement)


def test_unknown_claim_is_not_found(filings):
    with pytest.raises(AxiomateError) as raised:
        get_claim(filings, "0" * 64)
    assert raised.value.code == "not_found"


# Edge cases of the specification.
def test_same_figure_in_a_sentence_and_in_a_table_gives_two_claims(filings):
    sentence = submit(filings, claim_of(filings, "everi_2024q1_revenue"))
    table = claim_of(filings, "everi_2024q1_revenue")
    text = filings.execute("SELECT canonical_text FROM document WHERE id = ?", (table["document_id"],)).fetchone()[0]
    start = text.index("Total revenues\t189,346\t200,472")
    end = start + len("Total revenues\t189,346")
    row = filings.execute("SELECT idx FROM segment WHERE document_id = ? AND start <= ? AND end >= ?",
                          (table["document_id"], start, end)).fetchone()[0]
    table.update(span_start=start, span_end=end, quote=text[start:end], segment_index=row,
                 status="formal-with-assumptions")
    table["atoms"][0]["arguments"]["3"] = {"state": "assumed", "value": {
        "precision": "exact", "low": "189346000", "high": "189346000", "stated": "189346", "scale": "thousands",
        "unit": "currency", "currency": "USD"}}
    table["assumptions"] = [{"statement": "The table is in thousands of dollars", "atom": 0, "place": 3,
                             "origin": "human"}]
    assert submit(filings, table).claim_id != sentence.claim_id
    assert count(filings) == 2


def test_denied_statement_is_an_atom_under_negation(filings):
    claim = claim_of(filings, "everi_2024q1_revenue")
    claim["tree"] = {"op": "not", "args": [{"atom": 0}]}
    result = submit(filings, claim)
    assert get_claim(filings, result.claim_id)["tree"] == {"op": "not", "args": [{"atom": 0}]}


@pytest.mark.parametrize("amount", [
    {"precision": "range", "low": "180000000", "high": "190000000", "stated": "180", "scale": "millions"},
    {"precision": "at_least", "low": "189300000", "high": "189300000", "stated": "189.3", "scale": "millions"},
    {"precision": "approximate", "low": "189300000", "high": "189300000", "stated": "189.3", "scale": "millions"},
])
def test_range_bound_and_approximate_values_are_stored_as_such(filings, amount):
    claim = claim_of(filings, "everi_2024q1_revenue")
    claim["atoms"][0]["arguments"]["3"]["value"].update(amount)
    result = submit(filings, claim)
    stored = get_claim(filings, result.claim_id)["atoms"][0]["arguments"]["3"]["value"]
    assert {k: stored[k] for k in amount} == amount


def test_relative_period_is_stored_explicitly_with_its_assumption(filings):
    result = submit(filings, claim_of(filings, "everi_2023q1_net_income"))
    stored = get_claim(filings, result.claim_id)
    assert "the same period in the prior year" in stored["quote"]
    period = stored["atoms"][0]["arguments"]["2"]
    assert period["state"] == "assumed" and (period["value"]["start"], period["value"]["end"]) == \
        ("2023-01-01", "2023-03-31")
    assert [(a["atom"], a["place"]) for a in stored["assumptions"]] == [(0, 2)]
    assert stored["status"] == "formal-with-assumptions"


def test_non_calendar_fiscal_year_keeps_fiscal_label_and_explicit_dates(filings):
    result = submit(filings, claim_of(filings, "geospace_fy2021q3_rental_revenue"))
    period = get_claim(filings, result.claim_id)["atoms"][0]["arguments"]["2"]["value"]
    assert (period["fiscal_year"], period["fiscal_period"], period["start"], period["end"]) == \
        (2021, "Q3", "2021-04-01", "2021-06-30")


# Command line (contract: contracts/cli.md).
def run(capsys, *args):
    code = main(list(args))
    return code, json.loads(capsys.readouterr().out)


def test_command_line_claim_add_and_correction(filings, tmp_path, capsys):
    store_path = filings.execute("PRAGMA database_list").fetchone()[2]
    claim = claim_of(filings, "everi_2024q1_revenue")
    text = json.dumps(claim).replace('"stated": "189.3"', '"stated": 189.30')  # a JSON number, read exactly
    path = tmp_path / "claim.json"
    path.write_text(text, encoding="utf-8")
    code, first = run(capsys, "--db", store_path, "claim", "add", str(path))
    assert code == 0 and first["version"] == 1 and first["status"] == "formal" and first["created"] is True
    assert get_claim(filings, first["claim_id"])["atoms"][0]["arguments"]["3"]["value"]["stated"] == "189.3"

    changed = copy.deepcopy(claim)
    changed["atoms"][0]["arguments"]["5"]["value"] = "guidance"
    path.write_text(json.dumps(changed), encoding="utf-8")
    code, second = run(capsys, "--db", store_path, "claim", "add", str(path), "--supersedes", first["claim_id"])
    assert code == 0 and second["claim_id"] == first["claim_id"] and second["version"] == 2

    path.write_text(json.dumps(dict(claim, quote="not in the text")), encoding="utf-8")
    code, out = run(capsys, "--db", store_path, "claim", "add", str(path))
    assert code != 0 and out["error"] == "span_mismatch" and set(out) == {"error", "field", "message"}

    path.write_text("{not json", encoding="utf-8")
    code, out = run(capsys, "--db", store_path, "claim", "add", str(path))
    assert code != 0 and out["error"] == "schema_invalid"
    code, out = run(capsys, "--db", store_path, "claim", "add", str(tmp_path / "missing.json"))
    assert code != 0 and out["error"] == "unreadable_file"
