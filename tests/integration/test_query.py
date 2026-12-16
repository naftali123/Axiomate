"""Story 3 acceptance scenarios on the generic store (spec 001, task T048; plan decision 15)."""
import json

import pytest

import support
from axiomate.claims.query import claim_source, list_claims
from axiomate.claims.submit import submit
from axiomate.cli import main
from axiomate.errors import AxiomateError

ORRSTOWN = "0000826154"
EVERI = "0001318568"


@pytest.fixture
def stored(filings):
    """A store with every good claim; returns claim ids by fixture name."""
    ids = {}
    for path in support.GOOD:
        fixture = support.load(path)
        ids[fixture["name"]] = submit(filings, support.submission(filings, fixture)).claim_id
    return filings, ids


def ids_of(claims):
    return [c["claim_id"] for c in claims]


def period_end(claim):
    """The end of the period place of the claim's first atom: the first key of the stable order."""
    return claim["atoms"][0]["arguments"]["2"]["value"]["end"]


def key(claim):
    return (period_end(claim), claim["said_on"], claim["document_id"], claim["segment_index"], claim["claim_id"],
            claim["version"])


def net_income(conn, cik=ORRSTOWN, year=1996, period=None, **options):
    arguments = {"1.id": cik, "2.fiscal_year": year}
    if period is not None:
        arguments["2.fiscal_period"] = period
    return list_claims(conn, "net_income", arguments, **options)


# Scenario 1: only claims with a matching atom, in a stable order.
def test_query_returns_exactly_the_claims_for_company_predicate_and_period(stored):
    conn, ids = stored
    found = net_income(conn, period="9M")
    # The 1997 claim compares with the first nine months of 1996, so one of its atoms matches too.
    assert set(ids_of(found)) == {ids["orrstown_1996_9m_net_income"], ids["orrstown_1996_9m_net_income_restated"],
                                  ids["orrstown_1997_9m_ni_change"]}
    # Every matching atom ends on 1996-09-30, so the order is by date said, document, segment and id.
    rest = [(c["said_on"], c["document_id"], c["segment_index"], c["claim_id"]) for c in found]
    assert rest == sorted(rest) and ids_of(found)[0] == ids["orrstown_1996_9m_net_income"]


def test_query_without_a_period_returns_the_whole_fiscal_year_in_order(stored):
    conn, ids = stored
    found = net_income(conn)
    assert set(ids_of(found)) == {ids["orrstown_1996_9m_net_income"], ids["orrstown_1996_9m_net_income_restated"],
                                  ids["orrstown_1996q3_net_income_restated"], ids["orrstown_1997_9m_ni_change"],
                                  ids["orrstown_1997q3_ni_change"]}


def test_any_atom_of_a_formula_can_match(stored):
    conn, ids = stored
    eps = list_claims(conn, "earnings_per_share", {"1.id": "783739", "2.fiscal_year": 1999, "2.fiscal_period": "Q1"})
    assert ids_of(eps) == [ids["southalabama_2000q1_ni_eps_both_years"]]
    pro_forma = list_claims(conn, "net_income", {"1.id": EVERI, "4": "adjusted"})
    assert ids_of(pro_forma) == [ids["everi_2023q1_pro_forma"]]


def test_all_arguments_must_match_the_same_atom(stored):
    conn, ids = stored
    # Net income of 1.6 million belongs to the 1999 atom only, not to the 2000 atoms of the same claim.
    found = list_claims(conn, "net_income", {"1.id": "783739", "2.fiscal_year": 1999, "3.low": "1600000"})
    assert ids_of(found) == [ids["southalabama_2000q1_ni_eps_both_years"]]
    assert list_claims(conn, "net_income", {"1.id": "783739", "2.fiscal_year": 2000, "3.low": "1600000"}) == []


def test_query_by_amount_and_enum_values(stored):
    conn, ids = stored
    found = list_claims(conn, "revenue", {"1.id": EVERI, "3.precision": "approximate", "5": "actual"})
    assert ids["everi_2024q1_total_revenue_change"] in ids_of(found)
    assert all(c["atoms"] for c in found)


def test_query_does_not_mix_companies_predicates_or_years(stored):
    conn, ids = stored
    assert ids_of(net_income(conn, EVERI, 2024)) == [ids["everi_2024q1_net_income"]]
    assert set(ids_of(net_income(conn, EVERI, 2023))) == {ids["everi_2023q1_net_income"], ids["everi_2023q1_pro_forma"]}
    assert list_claims(conn, "earnings_per_share", {"1.id": EVERI, "2.fiscal_year": 2024}) == []
    assert list_claims(conn, "revenue", {"1.id": "0000000001"}) == []


def test_company_keys_may_be_given_without_leading_zeros(stored):
    conn, _ = stored
    assert ids_of(net_income(conn, "826154")) == ids_of(net_income(conn, ORRSTOWN))
    assert ids_of(net_income(conn, 826154)) == ids_of(net_income(conn, ORRSTOWN))


def test_query_order_does_not_depend_on_the_order_of_submission(filings):
    for path in reversed(support.GOOD):
        submit(filings, support.submission(filings, support.load(path)))
    found = net_income(filings)
    assert len(found) == 5


def test_query_returns_the_latest_version_unless_all_are_asked_for(stored):
    conn, ids = stored
    claim = support.submission(conn, support.good("everi_2024q1_net_income"))
    claim["atoms"][0]["arguments"]["3"]["value"]["precision"] = "exact"
    submit(conn, claim, supersedes=ids["everi_2024q1_net_income"])
    latest = net_income(conn, EVERI, 2024)
    precision = lambda c: c["atoms"][0]["arguments"]["3"]["value"]["precision"]
    assert [(c["version"], precision(c)) for c in latest] == [(2, "exact")]
    every = net_income(conn, EVERI, 2024, all_versions=True)
    assert [(c["version"], precision(c)) for c in every] == [(1, "approximate"), (2, "exact")]


def test_a_claim_corrected_to_another_period_leaves_the_old_query(stored):
    conn, ids = stored
    claim = support.submission(conn, support.good("everi_2024q1_net_income"))
    claim["atoms"][0]["arguments"]["2"]["value"].update(fiscal_year=2023, start="2023-01-01", end="2023-03-31")
    submit(conn, claim, supersedes=ids["everi_2024q1_net_income"])
    assert net_income(conn, EVERI, 2024) == []
    assert len(net_income(conn, EVERI, 2024, all_versions=True)) == 1
    assert len(net_income(conn, EVERI, 2023)) == 3


@pytest.mark.parametrize("predicate, arguments, code, field", [
    ("ebitda", {}, "unknown_predicate", "predicate"),
    ("revenue", {"9.id": "1"}, "unknown_place", "9.id"),
    ("revenue", {"x.id": "1"}, "schema_invalid", "x.id"),
    ("revenue", {"1.colour": "red"}, "schema_invalid", "1.colour"),
    ("revenue", {"2.fiscal_year": "soon"}, "schema_invalid", "2.fiscal_year"),
    ("revenue", {"4.basis": "reported"}, "schema_invalid", "4.basis"),
    ("revenue", {"1.id": "ACME"}, "schema_invalid", "1.id"),
])
def test_malformed_query_is_rejected(filings, predicate, arguments, code, field):
    with pytest.raises(AxiomateError) as raised:
        list_claims(filings, predicate, arguments)
    assert (raised.value.code, raised.value.field) == (code, field)


# Scenario 2 (SC-006): the source sentence in one lookup.
def test_source_gives_the_exact_span_sentence_document_and_date(stored):
    conn, ids = stored
    fixture = support.good("everi_2024q1_revenue")
    source = claim_source(conn, ids["everi_2024q1_revenue"])
    assert set(source) == {"claim_id", "version", "document_id", "published_on", "segment_index", "segment_text",
                           "span_start", "span_end", "quote"}
    assert source["document_id"] == support.document_ids()["everi_2024q1_10q.html"]
    assert source["published_on"] == "2024-05-08" and source["quote"] == fixture["quote"]
    assert fixture["quote"] in source["segment_text"]
    text = conn.execute("SELECT canonical_text FROM document WHERE id = ?", (source["document_id"],)).fetchone()[0]
    assert text[source["span_start"]:source["span_end"]] == source["quote"]


def test_every_stored_claim_traces_to_its_text(stored):
    """SC-003: 100% of stored claims have a span that matches the stored text."""
    conn, ids = stored
    for claim_id in ids.values():
        source = claim_source(conn, claim_id)
        assert source["quote"] in source["segment_text"]


def test_source_of_an_earlier_version_and_of_an_unknown_claim(stored):
    conn, ids = stored
    other = support.submission(conn, support.good("everi_2024q1_net_income"))
    submit(conn, other, supersedes=ids["everi_2024q1_revenue"])
    assert claim_source(conn, ids["everi_2024q1_revenue"])["quote"] == other["quote"]
    assert claim_source(conn, ids["everi_2024q1_revenue"], version=1)["quote"] == support.good("everi_2024q1_revenue")["quote"]
    for arguments in ({"claim_id": "0" * 64}, {"claim_id": ids["everi_2024q1_revenue"], "version": 9}):
        with pytest.raises(AxiomateError) as raised:
            claim_source(conn, **arguments)
        assert raised.value.code == "not_found"


# Scenario 3: flags and assumptions come back with the claim.
def test_flags_and_assumptions_are_returned_with_the_claim(stored):
    conn, ids = stored
    found = list_claims(conn, "revenue", {"1.id": EVERI, "2.fiscal_year": 2024, "2.fiscal_period": "Q1"})
    by_id = {c["claim_id"]: c for c in found}
    reason = by_id[ids["everi_2024q1_revenue_reason"]]
    assert reason["status"] == "not-formalizable" and reason["flags"][0]["reason"] == "vague_quantity"
    assert reason["assumptions"][0]["origin"] == "human"
    change = by_id[ids["everi_2024q1_revenue_change"]]
    assert change["status"] == "formal-with-assumptions" and len(change["assumptions"]) == 2 and change["flags"] == []
    assert by_id[ids["everi_2024q1_revenue"]]["flags"] == [] and by_id[ids["everi_2024q1_revenue"]]["assumptions"] == []


# Command line (contract: contracts/cli.md).
def run(capsys, *args):
    code = main(list(args))
    return code, json.loads(capsys.readouterr().out)


def test_command_line_list_source_and_export(stored, capsys):
    conn, ids = stored
    path = conn.execute("PRAGMA database_list").fetchone()[2]
    code, found = run(capsys, "--db", path, "claim", "list", "--predicate", "net_income", "--arg", "1.id=826154",
                      "--arg", "2.fiscal_year=1996", "--arg", "2.fiscal_period=9M")
    assert code == 0 and len(found) == 3 and found[0]["claim_id"] == ids["orrstown_1996_9m_net_income"]
    assert all(c["assumptions"] for c in found[1:])

    code, source = run(capsys, "--db", path, "claim", "source", ids["orrstown_1996_9m_eps"])
    assert code == 0 and "1.72" in source["quote"] and source["published_on"].startswith("1996-")

    code, out = run(capsys, "--db", path, "claim", "source", "0" * 64)
    assert code != 0 and out["error"] == "not_found"
    code, out = run(capsys, "--db", path, "claim", "list", "--predicate", "ebitda")
    assert code != 0 and out["error"] == "unknown_predicate"
    code, out = run(capsys, "--db", path, "claim", "list", "--predicate", "revenue", "--arg", "1.id")
    assert code != 0 and out["error"] == "schema_invalid" and out["field"] == "arg"

    code, dump = run(capsys, "--db", path, "export")
    assert code == 0 and len(dump["claim"]) == len(ids) and len(dump["document"]) == 10
