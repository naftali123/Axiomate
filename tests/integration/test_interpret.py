"""Interpretation from stored replies: Story 2 of spec 002 (tasks T017, T019, T020, T040, T042).

No model is called. Candidates are atoms (data model: Candidate); code builds
the claim of spec 001 (plan decisions 15-16, 20); runs and outcomes go to the
shared `run` and `outcome` tables (plan decision 14)."""
import json
import sqlite3

import pytest

import support
from axiomate.claims.query import get_claim
from axiomate.cli import main
from axiomate.documents.segment import Segment
from axiomate.errors import AxiomateError
from axiomate.interpret.replies import ReplyStore, reply_key
from axiomate.interpret.run import interpret
from axiomate.interpret.select import request_text, select
from axiomate.registry.registry import load_catalog
from axiomate.store import db

DOC = support.document_ids()["everi_2024q1_10q.html"]
VERSION, MODEL = "test-1", "test-model"
CATALOG = load_catalog().version
PUBLISHER = {"scheme": "cik", "id": "0001318568"}
Q1_2024 = {"kind": "duration", "fiscal_year": 2024, "fiscal_period": "Q1", "start": "2024-01-01", "end": "2024-03-31"}
Q1_2023 = {"kind": "duration", "fiscal_year": 2023, "fiscal_period": "Q1", "start": "2023-01-01", "end": "2023-03-31"}


def given(value):
    return {"state": "given", "value": value}


def money(stated, low, scale, precision="approximate"):
    return {"precision": precision, "low": low, "high": low, "stated": stated, "scale": scale, "unit": "currency",
            "currency": "USD"}


PROSE = {
    "quote": "to approximately $189.3 million for the three months ended March 31, 2024", "predicate": "revenue",
    "places": {"1": {"state": "unspecified"}, "2": given(Q1_2024), "3": given(money("189.3", "189300000", "millions")),
               "4": given("reported"), "5": given("actual"), "6": {"state": "absent"}},
}
CHANGE = PROSE | {
    "quote": "Total revenues decreased by approximately $11.1 million",
    "places": PROSE["places"] | {"3": given(money("11.1", "-11100000", "millions")), "6": given(Q1_2023)},
    "assumptions": [{"statement": "The period is stated later in the sentence", "place": 2},
                    {"statement": "The prior-year period is the three months ended March 31, 2023", "place": 6}],
}
ROW = PROSE | {
    "quote": "189,346",
    "places": PROSE["places"] | {"3": given(money("189346", "189346000", "thousands", "exact"))},
    "assumptions": [{"statement": "First column is the three months ended March 31, 2024, per the table heading", "place": 2},
                    {"statement": "In thousands, per the table heading", "place": 3}],
}
COMPONENT = ROW | {
    "quote": "97,122", "predicate": "financial_figure",
    "places": ROW["places"] | {"3": given(money("97122", "97122000", "thousands", "exact")),
                               "7": given({"quote": "Games total revenues"})},
    "flags": [{"reason": "unmapped_metric", "note": "Revenue of the Games segment, not total revenue"}],
}


def as_reply(candidate: dict) -> dict:
    """The candidate as a reply holds it: places as a list (data model: Candidate)."""
    return candidate | {"places": [{"place": int(n), "state": p["state"], "value": p.get("value")}
                                   for n, p in candidate["places"].items()]}


def layout(conn):
    text = conn.execute("SELECT canonical_text FROM document WHERE id = ?", (DOC,)).fetchone()[0]
    segments = [Segment(r["start"], r["end"], r["kind"]) for r in conn.execute(
        "SELECT start, end, kind FROM segment WHERE document_id = ? ORDER BY idx", (DOC,))]
    return text, segments, select(text, segments)


def write_replies(conn, directory, candidates_for: dict[str, list], broken: str | None = None) -> ReplyStore:
    """A stored reply for every selected segment: empty unless the segment contains one of the given keys."""
    text, segments, chosen = layout(conn)
    store = ReplyStore(directory)
    used = set()
    for selection in chosen:
        body = text[segments[selection.index].start:segments[selection.index].end]
        request = request_text(text, segments, selection)
        needle = next((n for n in candidates_for if n in body and n not in used), None)
        reply = {"candidates": [as_reply(c) for c in candidates_for[needle]]} if needle else {"candidates": []}
        if needle:
            used.add(needle)
        if broken and broken in body:
            reply = {"oops": True}
        store.write({"key": reply_key(VERSION, MODEL, CATALOG, request), "instruction_version": VERSION,
                     "catalog_version": CATALOG, "model": MODEL, "served_model": MODEL, "request_text": request,
                     "reply": reply, "input_tokens": 0, "output_tokens": 0})
    assert used == set(candidates_for), "a test candidate found no selected segment"
    return store


def run(conn, store, **options):
    return interpret(conn, DOC, store, instruction_version=VERSION, model=MODEL, **options)


def outcomes(conn):
    return [(r["outcome"], r["check"], r["atom_index"], r["place"]) for r in conn.execute(
        'SELECT outcome, "check", atom_index, place FROM outcome ORDER BY segment_index, seq')]


def stored(conn, seq=0):
    claim_id = conn.execute("SELECT claim_id FROM outcome ORDER BY segment_index, seq LIMIT 1 OFFSET ?", (seq,)).fetchone()[0]
    return get_claim(conn, claim_id)


def count(conn, table):
    return conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


SENTENCE = "Total revenues decreased by approximately $11.1 million"


# Scenario 1: candidates are proposed, each with the exact span it rests on.
def test_passed_candidates_become_stored_claims_traceable_to_their_text(filings, tmp_path):
    result = run(filings, write_replies(filings, tmp_path, {SENTENCE: [PROSE, CHANGE]}))
    assert (result["candidates"], result["passed"], result["flagged"], result["rejected"]) == (2, 2, 0, 0)
    assert result["calls_made"] == 0 and result["replies_reused"] == result["segments_selected"] > 20
    text = layout(filings)[0]
    for seq, candidate in enumerate((PROSE, CHANGE)):
        claim = stored(filings, seq)
        assert text[claim["span_start"]:claim["span_end"]] == candidate["quote"] == claim["quote"]
        assert claim["said_on"] == "2024-05-08" and claim["tree"] == {"atom": 0}
        assert claim["atoms"][0]["predicate"] == "revenue"
        # Place 1 left unspecified: the publisher, from the document's attributes.
        assert claim["atoms"][0]["arguments"]["1"] == {"state": "given", "value": PUBLISHER}
    assert stored(filings, 0)["status"] == "formal" and stored(filings, 1)["status"] == "formal-with-assumptions"


# Scenario 2: what comes from the table heading is a named assumption with origin "model".
def test_table_row_candidate_carries_its_assumptions_with_origin_model(filings, tmp_path):
    assert run(filings, write_replies(filings, tmp_path, {"Total revenues\t189,346": [ROW]}))["passed"] == 1
    claim = stored(filings)
    assert claim["status"] == "formal-with-assumptions"
    assert [(a["atom"], a["place"], a["origin"]) for a in claim["assumptions"]] == [(0, 2, "model"), (0, 3, "model")]
    assert [claim["atoms"][0]["arguments"][n]["state"] for n in ("2", "3")] == ["assumed", "assumed"]


def test_table_row_candidate_without_its_assumptions_is_flagged_by_the_gate(filings, tmp_path):
    result = run(filings, write_replies(filings, tmp_path, {"Total revenues\t189,346": [ROW | {"assumptions": []}]}))
    assert (result["passed"], result["flagged"]) == (0, 1)
    assert outcomes(filings) == [("flagged", "period", 0, 2)]
    claim = stored(filings)
    assert claim["status"] == "not-formalizable"
    assert [(f["reason"], f["atom"], f["place"]) for f in claim["flags"]] == [
        ("underspecified_time", 0, 2), ("missing_background", 0, 3)]


# Scenario 3: what cannot be expressed is proposed with a flag, not dropped and not guessed.
def test_figure_outside_the_metrics_is_stored_as_a_financial_figure_with_its_label(filings, tmp_path):
    result = run(filings, write_replies(filings, tmp_path, {"Games total revenues\t97,122": [COMPONENT]}))
    assert (result["candidates"], result["flagged"]) == (1, 1)
    claim = stored(filings)
    atom = claim["atoms"][0]
    assert claim["status"] == "not-formalizable" and atom["predicate"] == "financial_figure"
    start, end = atom["arguments"]["7"]["value"]["span"]
    assert layout(filings)[0][start:end] == "Games total revenues"
    assert atom["arguments"]["3"]["value"]["low"] == "97122000"
    assert [(f["reason"], f["resolved"]) for f in claim["flags"]] == [("unmapped_metric", False)]


def test_a_place_the_text_leaves_open_is_stored_unspecified_with_its_flag(filings, tmp_path):
    vague = PROSE | {"places": PROSE["places"] | {"3": {"state": "unspecified"}},
                     "flags": [{"reason": "vague_quantity", "place": 3, "note": "no figure"}]}
    assert run(filings, write_replies(filings, tmp_path, {SENTENCE: [vague]}))["flagged"] == 1
    claim = stored(filings)
    assert claim["status"] == "not-formalizable" and claim["atoms"][0]["arguments"]["3"] == {"state": "unspecified"}
    assert [(f["reason"], f["atom"], f["place"]) for f in claim["flags"]] == [("vague_quantity", 0, 3)]


def test_a_denied_figure_is_stored_under_a_negation(filings, tmp_path):
    assert run(filings, write_replies(filings, tmp_path, {SENTENCE: [PROSE | {"negated": True}]}))["passed"] == 1
    assert stored(filings)["tree"] == {"op": "not", "args": [{"atom": 0}]}


@pytest.mark.parametrize("candidate, decided", [
    (PROSE | {"quote": "to approximately $189.4 million for the three months ended March 31, 2024"}, ("quote", None, None)),
    (PROSE | {"quote_occurrence": 2}, ("quote", None, None)),
    (PROSE | {"predicate": "financial_figure", "places": PROSE["places"] | {
        "7": given({"quote": "Games total revenues"})}}, ("quote", 0, 7)),  # label not in the segment
    (PROSE | {"places": PROSE["places"] | {"3": given(money("198.3", "198300000", "millions"))}}, ("value", 0, 3)),
    (PROSE | {"places": PROSE["places"] | {"3": given(money("189.3", "189300", "thousands"))}}, ("scale", 0, 3)),
    (PROSE | {"predicate": "ebitda"}, ("catalog", 0, None)),
    (PROSE | {"places": PROSE["places"] | {"2": given(Q1_2024 | {"end": "31 March 2024"})}}, ("catalog", 0, 2)),
    (PROSE | {"places": PROSE["places"] | {"4": {"state": "absent"}}}, ("catalog", 0, 4)),
    (PROSE | {"places": PROSE["places"] | {"3": {"state": "unspecified"}}}, ("catalog", 0, 3)),  # no flag covers it
    (PROSE | {"places": PROSE["places"] | {"9": given("x")}}, ("catalog", 0, 9)),
    (PROSE | {"flags": [{"reason": "gut feeling"}]}, ("schema", None, None)),
    (PROSE | {"assumptions": [{"statement": "", "place": 2}]}, ("schema", None, None)),
])
def test_bad_candidates_are_rejected_with_the_check_that_caught_them(filings, tmp_path, candidate, decided):
    result = run(filings, write_replies(filings, tmp_path, {SENTENCE: [candidate]}))
    assert (result["candidates"], result["rejected"]) == (1, 1)
    assert outcomes(filings) == [("rejected", *decided)]
    assert count(filings, "claim") == 0


def test_same_span_and_predicate_twice_in_a_reply_is_stored_once(filings, tmp_path):
    adjusted = PROSE | {"places": PROSE["places"] | {"4": given("adjusted")}}
    result = run(filings, write_replies(filings, tmp_path, {SENTENCE: [PROSE, PROSE, adjusted]}))
    assert (result["passed"], result["rejected"]) == (1, 2)
    assert outcomes(filings) == [("passed", None, None, None), ("rejected", "duplicate", None, None),
                                 ("rejected", "duplicate", None, None)]
    assert count(filings, "claim") == 1


def test_candidate_about_another_company_is_flagged(filings, tmp_path):
    other = PROSE | {"places": PROSE["places"] | {"1": given({"scheme": "cik", "id": "1"})}}
    assert run(filings, write_replies(filings, tmp_path, {SENTENCE: [other]}))["flagged"] == 1
    claim = stored(filings)
    assert claim["atoms"][0]["arguments"]["1"]["value"] == {"scheme": "cik", "id": "0000000001"}
    assert ("implicit_scope", 0, 1) in [(f["reason"], f["atom"], f["place"]) for f in claim["flags"]]


# Scenario 4: a second run reuses everything and changes nothing.
def test_second_run_makes_no_call_and_changes_nothing(filings, tmp_path):
    store = write_replies(filings, tmp_path, {"Total revenues decreased by approximately $11.1 million": [PROSE, CHANGE],
                                              "Total revenues\t189,346": [ROW]})
    def no_calls(text):
        raise AssertionError("the model must not be called")
    first = run(filings, store, client=no_calls)
    before = db.export(filings)
    second = run(filings, store, client=no_calls)
    assert db.export(filings) == before
    assert second == first | {"calls_made": 0, "replies_reused": first["segments_selected"]}
    assert first["candidates"] == first["passed"] + first["flagged"] + first["rejected"] == 3


# Scenario 5: an unreadable reply stores nothing, is reported, and does not stop the rest.
def test_unreadable_reply_is_counted_and_the_rest_is_processed(filings, tmp_path):
    store = write_replies(filings, tmp_path, {"Total revenues decreased by approximately $11.1 million": [PROSE]},
                          broken="Total revenues\t189,346")
    result = run(filings, store)
    assert result["replies_failed"] >= 1 and result["passed"] == 1


def test_missing_reply_without_permission_to_call_is_an_error_and_stores_nothing(filings, tmp_path):
    with pytest.raises(AxiomateError) as raised:
        run(filings, ReplyStore(tmp_path / "empty"))
    assert raised.value.code == "reply_missing"
    assert count(filings, "run") == 0


def test_missing_replies_are_requested_from_the_client_and_stored(filings, tmp_path):
    asked = []

    def client(text):
        asked.append(text)
        return {"reply": {"candidates": []}, "served_model": "test-model-2026", "input_tokens": 11, "output_tokens": 3}

    store = ReplyStore(tmp_path / "new")
    result = run(filings, store, client=client)
    assert result["calls_made"] == len(asked) == result["segments_selected"] and result["replies_reused"] == 0
    record = store.read(reply_key(VERSION, MODEL, CATALOG, asked[0]))
    assert record["request_text"] == asked[0] and record["served_model"] == "test-model-2026" and record["input_tokens"] == 11


def test_call_limit_stops_before_exceeding_and_keeps_what_was_paid_for(filings, tmp_path):
    store = ReplyStore(tmp_path / "limited")
    client = lambda text: {"reply": {"candidates": []}, "served_model": MODEL, "input_tokens": 1, "output_tokens": 1}
    with pytest.raises(AxiomateError) as raised:
        run(filings, store, client=client, max_calls=3)
    assert raised.value.code == "call_limit_reached"
    assert len(list((tmp_path / "limited").glob("*.json"))) == 3
    assert count(filings, "run") == 0


def test_failing_client_counts_as_a_failed_reply(filings, tmp_path):
    def client(text):
        raise AxiomateError("reply_failed", "the model declined", None)
    result = run(filings, ReplyStore(tmp_path / "down"), client=client)
    assert result["replies_failed"] == result["segments_selected"] and result["candidates"] == 0


def test_an_unavailable_service_stops_the_run_and_records_nothing(filings, tmp_path):
    def client(text):
        raise AxiomateError("model_unavailable", "no service", None)
    with pytest.raises(AxiomateError) as raised:
        run(filings, ReplyStore(tmp_path / "down"), client=client)
    assert raised.value.code == "model_unavailable"
    assert count(filings, "run") == 0


def test_unknown_document_is_not_found(filings, tmp_path):
    with pytest.raises(AxiomateError) as raised:
        interpret(filings, "0" * 64, ReplyStore(tmp_path), instruction_version=VERSION, model=MODEL)
    assert raised.value.code == "not_found"


# The shared run and outcome tables (plan decision 14).
def test_run_records_its_producer_versions_and_counts(filings, tmp_path):
    from axiomate.gate import RULES_VERSION
    result = run(filings, write_replies(filings, tmp_path, {SENTENCE: [PROSE, PROSE]}))
    row = filings.execute("SELECT * FROM run WHERE id = ?", (result["run_id"],)).fetchone()
    assert (row["producer"], row["document_id"], row["instruction_version"], row["model"], row["catalog_version"]) == \
        ("financial", DOC, VERSION, MODEL, CATALOG)
    assert json.loads(row["rules_version"]) == {"gate": RULES_VERSION}
    assert result["candidates"] == result["passed"] + result["flagged"] + result["rejected"] == count(filings, "outcome")
    keys = {r[0] for r in filings.execute("SELECT reply_key FROM outcome")}
    assert len(keys) == 1 and len(keys.pop()) == 64


def test_run_and_outcome_records_cannot_be_altered(filings, tmp_path):
    run(filings, write_replies(filings, tmp_path, {SENTENCE: [PROSE]}))
    for table in ("run", "outcome"):
        for statement in (f"UPDATE {table} SET rowid = rowid", f"DELETE FROM {table}"):
            with pytest.raises(sqlite3.DatabaseError, match="immutable"):
                filings.execute(statement)


# Command line (contract: contracts/cli.md).
def test_command_line_interpret_from_stored_replies(filings, tmp_path, capsys, monkeypatch):
    from axiomate.interpret import run as run_module
    monkeypatch.setattr(run_module, "MODEL", MODEL)
    monkeypatch.setattr(run_module, "INSTRUCTION_VERSION", VERSION)
    write_replies(filings, tmp_path / "replies", {"Total revenues decreased by approximately $11.1 million": [PROSE]})
    store_path = filings.execute("PRAGMA database_list").fetchone()[2]
    assert main(["--db", store_path, "interpret", DOC, "--replies", str(tmp_path / "none")]) != 0
    assert json.loads(capsys.readouterr().out)["error"] == "reply_missing"
    assert main(["--db", store_path, "interpret", DOC, "--replies", str(tmp_path / "replies")]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["passed"] == 1 and out["calls_made"] == 0 and len(out["run_id"]) == 64


# Evaluation against tagged figures (task T027).
def test_report_states_precision_coverage_and_pass_rate_with_their_thresholds(filings, tmp_path):
    from axiomate.evaluate.report import build
    wrong_period = ROW | {"quote": "200,472", "places": ROW["places"] | {"3": given(money("200472", "200472000", "thousands", "exact"))}}
    run(filings, write_replies(filings, tmp_path / "replies", {"Total revenues\t189,346": [ROW, wrong_period, COMPONENT]}))
    splits = tmp_path / "eval" / "splits.json"
    splits.parent.mkdir()
    entry = {"file": "everi_2024q1_10q.html", "filings": str(support.DOCS), "facts": str(support.FIXTURES / "facts")}
    splits.write_text(json.dumps({"development": [entry], "held_out": []}), encoding="utf-8")
    report = build(filings, "development", splits_path=splits, instruction_version=VERSION, model=MODEL)
    assert report["precision"] == {"numerator": 1, "denominator": 2, "value": "0.5000", "threshold": "0.98", "met": False}
    assert report["coverage"]["numerator"] == 1 and report["coverage"]["denominator"] == report["tagged_figures"] > 5
    assert report["pass_rate"]["numerator"] == 2 and report["pass_rate"]["denominator"] == 3
    assert [d["fields"] for d in report["disagreements"]] == [["period"]] and report["thresholds_met"] is False
    with pytest.raises(AxiomateError) as raised:
        build(filings, "development", splits_path=splits, instruction_version="other", model=MODEL)
    assert raised.value.code == "not_found"


def test_prose_sample_takes_passed_sentence_claims_by_a_fixed_step(filings, tmp_path):
    from axiomate.evaluate.sample import prose_sample
    run(filings, write_replies(filings, tmp_path / "replies", {
        SENTENCE: [PROSE, CHANGE], "Total revenues\t189,346": [ROW]}))
    splits = tmp_path / "eval" / "splits.json"
    splits.parent.mkdir()
    entry = {"file": "everi_2024q1_10q.html", "filings": str(support.DOCS), "facts": str(support.FIXTURES / "facts")}
    splits.write_text(json.dumps({"held_out": [entry]}), encoding="utf-8")
    drawn = prose_sample(filings, "held_out", size=1, splits_path=splits, instruction_version=VERSION, model=MODEL)
    assert (drawn["population"], drawn["step"], len(drawn["sample"])) == (2, 2, 1)
    assert drawn["sample"][0]["quote"] in (PROSE["quote"], CHANGE["quote"])
    assert drawn["sample"][0]["quote"] in drawn["sample"][0]["sentence"]
    assert prose_sample(filings, "held_out", size=30, splits_path=splits, instruction_version=VERSION, model=MODEL)["step"] == 1
