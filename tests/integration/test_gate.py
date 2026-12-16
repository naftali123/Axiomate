"""The validation gate on atoms: Story 1 of spec 002 (tasks T036, T038).

Data model: which checks apply to which place type; plan decision 1: the order
of checks; plan decision 8: what an assumption excuses."""
import copy
import json

import pytest

import support
from axiomate.claims import formula
from axiomate.cli import main
from axiomate.errors import AxiomateError
from axiomate.gate.check import check, check_claim
from axiomate.registry.registry import load_catalog

GATE = support.FIXTURES / "gate"
FROM_FACTS = json.loads((GATE / "from_facts.json").read_text(encoding="utf-8"))["claims"]
PROBES = json.loads((GATE / "probes.json").read_text(encoding="utf-8"))
CORRUPTED = json.loads((GATE / "corrupted.json").read_text(encoding="utf-8"))
HAND = [support.load(p) for p in support.GOOD]
KINDS = ("digit", "scale", "sign", "period", "predicate", "hedge", "assumption")


def base_claim(conn, base_set: str, name: str) -> dict:
    if base_set == "hand":
        claim = support.submission(conn, support.good(name))
        del claim["status"]
        return claim
    source = FROM_FACTS if base_set == "facts" else PROBES
    return copy.deepcopy(next(item["claim"] for item in source if item["name"] == name))


def hand(conn, name: str) -> dict:
    return base_claim(conn, "hand", name)


def amount(claim: dict, atom: int = 0) -> dict:
    return claim["atoms"][atom]["arguments"]["3"]["value"]


def outcome(result) -> tuple:
    return result.outcome, result.check, result.atom_index, result.place


def flags(result) -> list[tuple]:
    return [(f["reason"], f.get("atom"), f.get("place")) for f in result.flags]


# Scenario 1: a claim that agrees with its quote passes.
def test_claim_that_agrees_with_its_quote_passes(filings):
    result = check(filings, hand(filings, "everi_2024q1_net_income"))
    assert (result.outcome, result.check, result.flags) == ("passed", None, [])


# Scenario 2: an amount that differs from the quote is rejected, naming atom and place.
@pytest.mark.parametrize("changes, checked", [
    ({"stated": "5.6", "low": "5600000", "high": "5600000"}, "value"),
    ({"low": "4600", "high": "4600"}, "value"),
    ({"scale": "thousands", "low": "4600", "high": "4600"}, "scale"),
    ({"low": "-4600000", "high": "-4600000"}, "sign"),
])
def test_amount_that_differs_from_the_quote(filings, changes, checked):
    claim = hand(filings, "everi_2024q1_net_income")
    amount(claim).update(changes)
    result = check(filings, claim)
    assert result.outcome != "passed" and (result.check, result.atom_index, result.place) == (checked, 0, 3)


def test_decrease_stated_as_an_increase_is_rejected(filings):
    claim = hand(filings, "cpa18_2021h1_ocf_change")
    amount(claim).update(low="1800000", high="1800000")
    assert outcome(check(filings, claim)) == ("rejected", "sign", 0, 3)


def test_a_change_takes_its_sign_from_the_direction_word(filings):
    claim = hand(filings, "geospace_fy2021q3_revenue_change")
    amount(claim, 1).update(low="-400000", high="-400000")
    assert outcome(check(filings, claim)) == ("rejected", "sign", 1, 3)
    # "decreased by $11.1 million, or 6%": the percentage is negative too.
    assert check(filings, hand(filings, "everi_2024q1_total_revenue_change")).outcome == "passed"


def test_rejection_in_a_formula_names_its_atom(filings):
    claim = hand(filings, "southalabama_2000q1_ni_eps_both_years")
    amount(claim, 2).update(stated="1.7", low="1700000", high="1700000")
    assert outcome(check(filings, claim)) == ("rejected", "value", 2, 3)


# Plan decision 8: an assumption excuses missing evidence, never a contradiction.
def test_assumed_amount_is_still_compared_with_the_text(filings):
    claim = hand(filings, "southalabama_2000_q1_net_income")
    assert claim["atoms"][0]["arguments"]["3"]["state"] == "assumed"
    amount(claim).update(stated="1834", low="1834000", high="1834000")
    assert outcome(check(filings, claim)) == ("rejected", "value", 0, 3)


def test_assumed_amount_excuses_the_scale_but_not_the_sign(filings):
    claim = hand(filings, "southalabama_2000_q1_net_income")
    assert check(filings, claim).outcome == "passed"
    amount(claim).update(low="-1833000", high="-1833000")
    result = check(filings, claim)
    assert outcome(result) == ("flagged", "sign", 0, 3)
    assert flags(result) == [("missing_background", 0, 3)]


def test_assumed_period_that_the_text_contradicts_is_rejected(filings):
    claim = hand(filings, "geospace_fy2021q3_revenue_change")
    assert claim["atoms"][0]["arguments"]["2"]["state"] == "assumed"
    claim["atoms"][0]["arguments"]["2"]["value"].update(fiscal_year=2020, start="2020-04-01", end="2020-06-30")
    assert outcome(check(filings, claim)) == ("rejected", "period", 0, 2)


# Scenario 3: period or predicate with no evidence and no assumption does not pass as formal.
def test_period_that_contradicts_the_quote_is_rejected(filings):
    claim = hand(filings, "everi_2024q1_net_income")
    claim["atoms"][0]["arguments"]["2"]["value"].update(fiscal_year=2023, start="2023-01-01", end="2023-03-31")
    assert outcome(check(filings, claim)) == ("rejected", "period", 0, 2)


def test_period_without_evidence_or_assumption_is_flagged(filings):
    claim = hand(filings, "everi_2023q1_net_income")
    claim["atoms"][0]["arguments"]["2"]["state"] = "given"
    claim["assumptions"] = []
    result = check(filings, claim)
    assert outcome(result) == ("flagged", "period", 0, 2)
    assert flags(result) == [("underspecified_time", 0, 2)]


def test_a_period_place_with_its_own_span_is_read_there(filings):
    """"compared to $ 1,680,000 for the same period in 1996": the quote states 1997, the place reads its span."""
    claim = hand(filings, "orrstown_1997_9m_ni_change")
    assert check(filings, claim).outcome == "passed"
    del claim["atoms"][1]["arguments"]["2"]["span"]
    assert outcome(check(filings, claim)) == ("rejected", "period", 1, 2)


def test_predicate_named_nowhere_is_flagged_and_predicate_contradicted_is_rejected(filings):
    claim = copy.deepcopy(PROBES[0]["claim"])
    claim["assumptions"] = [a for a in claim["assumptions"] if "place" in a]
    unnamed = check(filings, claim)
    assert outcome(unnamed) == ("flagged", "predicate", 0, None)
    assert flags(unnamed)[0] == ("unmapped_metric", 0, None)
    # Named earlier in the same sentence: the segment is evidence, no assumption needed.
    same_sentence = hand(filings, "orrstown_1995_9m_net_income")
    same_sentence["assumptions"] = [a for a in same_sentence["assumptions"] if "place" in a]
    assert check(filings, same_sentence).outcome == "passed"
    swapped = hand(filings, "southalabama_2000_q1_net_income")
    swapped["atoms"][0]["predicate"] = "revenue"
    assert outcome(check(filings, swapped)) == ("rejected", "predicate", 0, None)


def test_component_of_a_metric_claimed_as_the_metric_is_flagged(filings):
    claim = hand(filings, "geospace_fy2021q3_rental_revenue")
    claim["atoms"][0]["predicate"] = "revenue"
    del claim["atoms"][0]["arguments"]["7"]
    claim["flags"] = []
    result = check(filings, claim)
    assert outcome(result) == ("flagged", "predicate", 0, None)
    assert flags(result) == [("unmapped_metric", 0, None)]


def test_a_figure_outside_the_metrics_is_always_flagged(filings):
    claim = hand(filings, "geospace_fy2021q3_rental_revenue")
    carried = check(filings, claim)
    assert (carried.outcome, carried.check, carried.flags) == ("flagged", None, [])  # the claim already carries unmapped_metric
    claim["flags"] = []
    added = check(filings, claim)
    assert outcome(added) == ("flagged", "predicate", 0, None)
    assert flags(added) == [("unmapped_metric", 0, None)]


# Scenario 4: a hedge the claim does not reflect is flagged.
def test_approximation_not_reflected_in_the_claim_is_flagged(filings):
    claim = hand(filings, "everi_2024q1_net_income")
    amount(claim)["precision"] = "exact"
    result = check(filings, claim)
    assert outcome(result) == ("flagged", "hedge", 0, 3)
    assert flags(result) == [("hedged_or_conditional", 0, 3)]


def _sentence_claim(text: str, quote: str, nature: str = "actual") -> formula.Claim:
    start = text.index(quote)
    return formula.check_catalog(formula.parse_claim({
        "document_id": "0" * 64, "span_start": start, "span_end": start + len(quote), "quote": quote,
        "said_on": "2024-05-08", "tree": {"atom": 0},
        "atoms": [{"predicate": "revenue", "tense": "none", "arguments": {
            "1": {"state": "given", "value": {"scheme": "cik", "id": "1318568"}},
            "2": {"state": "given", "value": {"kind": "duration", "fiscal_year": 2024, "fiscal_period": "Q2",
                                              "start": "2024-04-01", "end": "2024-06-30"}},
            "3": {"state": "given", "value": {"precision": "exact", "low": "5000000", "high": "5000000",
                                              "stated": "5", "scale": "millions", "unit": "currency",
                                              "currency": "USD"}},
            "4": {"state": "given", "value": "reported"}, "5": {"state": "given", "value": nature},
            "6": {"state": "absent"}}}]}), load_catalog())


def test_forward_looking_wording_flags_the_nature_place_and_conditional_wording_the_claim():
    text = "Revenue for the three months ended June 30, 2024 is expected to be $5 million."
    claim = _sentence_claim(text, text[:-1])
    result = check_claim(claim, load_catalog(), segment_text=text, segment_start=0, segment_kind="sentence")
    assert outcome(result) == ("flagged", "hedge", 0, 5)
    assert check_claim(_sentence_claim(text, text[:-1], nature="guidance"), load_catalog(), segment_text=text,
                       segment_start=0, segment_kind="sentence").outcome == "passed"
    text = "Revenue for the three months ended June 30, 2024 would be $5 million if demand holds."
    result = check_claim(_sentence_claim(text, text[:-1]), load_catalog(), segment_text=text, segment_start=0,
                         segment_kind="sentence")
    assert flags(result) == [("hedged_or_conditional", None, None)]


# Order of checks (plan decision 1): places in order, then predicate, then hedging; a contradiction wins.
def test_first_place_in_order_decides_a_rejection(filings):
    claim = hand(filings, "everi_2024q1_net_income")
    claim["atoms"][0]["arguments"]["2"]["value"].update(fiscal_year=2023, start="2023-01-01", end="2023-03-31")
    amount(claim).update(stated="5.6", low="5600000", high="5600000")
    assert outcome(check(filings, claim)) == ("rejected", "period", 0, 2)


def test_a_contradiction_wins_over_missing_evidence(filings):
    claim = hand(filings, "everi_2023q1_net_income")
    claim["atoms"][0]["arguments"]["2"]["state"] = "given"
    claim["assumptions"] = []
    claim["atoms"][0]["predicate"] = "revenue"
    assert outcome(check(filings, claim)) == ("rejected", "predicate", 0, None)


def test_all_missing_evidence_is_flagged_in_order(filings):
    claim = hand(filings, "everi_2023q1_net_income")
    claim["atoms"][0]["arguments"]["2"]["state"] = "given"
    claim["assumptions"] = []
    amount(claim)["precision"] = "exact"
    result = check(filings, claim)
    assert outcome(result) == ("flagged", "period", 0, 2)
    assert flags(result) == [("underspecified_time", 0, 2), ("hedged_or_conditional", 0, 3)]
    assert all(f["resolved"] is False and f["note"] for f in result.flags)


# Scenario 5: every outcome carries its reason.
def test_already_flagged_claim_is_reported_as_flagged(filings):
    result = check(filings, hand(filings, "everi_2024q1_revenue_reason"))
    assert result.outcome == "flagged"
    # The unspecified amount is not checked; "Games revenues" is a component of revenue.
    assert flags(result) == [("unmapped_metric", 0, None)]


def test_quote_that_is_not_in_the_text_is_rejected_by_the_quote_check(filings):
    claim = hand(filings, "everi_2024q1_net_income")
    claim["quote"] = "we had net income of approximately $4.7 million for the three months ended March 31, 2024"
    assert outcome(check(filings, claim)) == ("rejected", "quote", None, None)


def test_claim_rules_and_unknown_document_are_errors_not_outcomes(filings):
    claim = hand(filings, "everi_2024q1_net_income")
    for broken, code in [({k: v for k, v in claim.items() if k != "atoms"}, "schema_invalid"),
                         (dict(claim, document_id="0" * 64), "document_not_found")]:
        with pytest.raises(AxiomateError) as raised:
            check(filings, broken)
        assert raised.value.code == code
    unknown = copy.deepcopy(claim)
    unknown["atoms"][0]["predicate"] = "dividends"
    with pytest.raises(AxiomateError) as raised:
        check(filings, unknown)
    assert raised.value.code == "unknown_predicate"


def test_gate_is_deterministic_and_stores_nothing(filings):
    claim = hand(filings, "everi_2024q1_total_revenue_change")
    assert check(filings, claim) == check(filings, claim)
    assert filings.execute("SELECT count(*) FROM claim").fetchone()[0] == 0


# Verification, SC-004: correct claims pass, at least 98%.
def test_correct_claims_pass_at_least_98_percent(filings):
    results = {}
    for fixture in HAND:
        if fixture["expected_status"] != "not-formalizable":
            results[fixture["name"]] = check(filings, hand(filings, fixture["name"]))
    for item in FROM_FACTS:
        results[item["name"]] = check(filings, copy.deepcopy(item["claim"]))
    failed = {name: outcome(r) for name, r in results.items() if r.outcome != "passed"}
    assert len(results) >= 120
    assert 1 - len(failed) / len(results) >= 0.98, f"{len(results) - len(failed)}/{len(results)} passed\n" + "\n".join(
        f"{name}: {why}" for name, why in sorted(failed.items()))


def test_probes_pass_before_they_are_corrupted(filings):
    assert [check(filings, copy.deepcopy(p["claim"])).outcome for p in PROBES] == ["passed"] * len(PROBES)


# Verification, SC-003: every corrupted claim is caught, with the expected check, atom and place.
@pytest.mark.parametrize("case", CORRUPTED, ids=[c["name"] for c in CORRUPTED])
def test_every_corrupted_claim_is_caught_by_the_expected_check(filings, case):
    claim = support.corrupt(filings, base_claim(filings, case["base_set"], case["base"]), case["operations"])
    result = check(filings, claim)
    assert result.outcome != "passed", "a corrupted claim passed the gate"
    assert (result.check, result.atom_index, result.place) == \
        (case["expected_check"], case["expected_atom"], case["expected_place"])
    if case["expected_outcome"]:
        assert result.outcome == case["expected_outcome"]


def test_at_least_ten_corrupted_claims_of_each_kind():
    counts = {kind: sum(c["kind"] == kind for c in CORRUPTED) for kind in KINDS}
    assert min(counts.values()) >= 10 and set(c["kind"] for c in CORRUPTED) == set(KINDS)


# Command line (contract: contracts/cli.md).
def test_command_line_claim_check(filings, tmp_path, capsys):
    store_path = filings.execute("PRAGMA database_list").fetchone()[2]
    path = tmp_path / "claim.json"
    claim = hand(filings, "everi_2024q1_net_income")
    path.write_text(json.dumps(claim), encoding="utf-8")
    assert main(["--db", store_path, "claim", "check", str(path)]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "outcome": "passed", "check": None, "atom_index": None, "place": None, "message": None, "flags": []}

    amount(claim)["precision"] = "exact"
    path.write_text(json.dumps(claim), encoding="utf-8")
    assert main(["--db", store_path, "claim", "check", str(path)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert (out["outcome"], out["check"], out["atom_index"], out["place"]) == ("flagged", "hedge", 0, 3)
    assert out["flags"][0]["reason"] == "hedged_or_conditional"

    path.write_text(json.dumps({k: v for k, v in claim.items() if k != "atoms"}), encoding="utf-8")
    assert main(["--db", store_path, "claim", "check", str(path)]) != 0
    assert json.loads(capsys.readouterr().out)["error"] == "schema_invalid"
    assert filings.execute("SELECT count(*) FROM claim").fetchone()[0] == 0
