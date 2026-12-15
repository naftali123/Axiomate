"""The comparison with tagged figures, on hand-built cases (tasks T026, T043).

A claim is a stored claim of spec 001 (as `get_claim` returns it) with one
atom, possibly under a negation. It agrees with the tag it cites when the
predicate, the amount's base value and the period place are the tag's, and it
states a level: no baseline, not negated (data model: evaluation report)."""
import copy

from axiomate.evaluate.tagged import judge, locate

FACT = {"id": "f1", "metric": "revenue", "shown": "189,346", "value": "189346000", "period_kind": "duration",
        "period_start": "2024-01-01", "period_end": "2024-03-31", "start": 100, "end": 107}
OTHER = FACT | {"id": "f2", "shown": "200,201", "value": "200201000", "period_start": "2023-01-01",
                "period_end": "2023-03-31", "start": 108, "end": 115}
CLAIM = {
    "claim_id": "c1", "quote": "189,346", "span_start": 100, "span_end": 107, "tree": {"atom": 0},
    "atoms": [{"predicate": "revenue", "tense": "none", "arguments": {
        "1": {"state": "given", "value": {"scheme": "cik", "id": "0001318568"}},
        "2": {"state": "assumed", "value": {"kind": "duration", "fiscal_year": 2024, "fiscal_period": "Q1",
                                            "start": "2024-01-01", "end": "2024-03-31"}},
        "3": {"state": "assumed", "value": {"precision": "exact", "low": "189346000", "high": "189346000",
                                            "stated": "189346", "scale": "thousands", "unit": "currency",
                                            "currency": "USD"}},
        "4": {"state": "given", "value": "reported"}, "5": {"state": "given", "value": "actual"}}}],
}


def claim(claim_id="c1", predicate=None, amount=None, period=None, **top):
    built = copy.deepcopy(CLAIM) | {"claim_id": claim_id} | top
    atom = built["atoms"][0]
    if predicate:
        atom["predicate"] = predicate
    if amount:
        atom["arguments"]["3"]["value"].update(amount)
    if period:
        atom["arguments"]["2"]["value"].update(period)
    return built


def counts(result):
    return result["citing"], result["agreeing"], result["covered"]


def test_a_claim_on_the_tagged_figure_that_says_what_the_tag_says_agrees():
    result = judge([claim()], [FACT, OTHER])
    assert counts(result) == (1, 1, 1) and result["tagged_figures"] == 2
    assert result["uncited_tags"] == ["f2"] and result["disagreements"] == []


def test_a_claim_elsewhere_in_the_text_cites_nothing():
    assert counts(judge([claim(span_start=300, span_end=307)], [FACT])) == (0, 0, 0)


def test_each_kind_of_disagreement_is_named_and_does_not_cover_the_tag():
    baseline = claim()
    baseline["atoms"][0]["arguments"]["6"] = {"state": "given", "value": {
        "kind": "duration", "fiscal_year": 2023, "fiscal_period": "Q1", "start": "2023-01-01", "end": "2023-03-31"}}
    cases = {
        "value": claim(amount={"low": "189346", "high": "189346"}),
        "period": claim(period={"start": "2023-01-01", "end": "2023-03-31"}),
        "predicate": claim(predicate="net_income"),
        "baseline": baseline,
        "negated": claim(tree={"op": "not", "args": [{"atom": 0}]}),
    }
    for field, wrong in cases.items():
        result = judge([wrong], [FACT])
        assert counts(result) == (1, 0, 0), field
        assert result["disagreements"][0]["fields"] == [field] and result["disagreements"][0]["tag_id"] == "f1"
        assert result["disagreements"][0]["claim_id"] == "c1"


def test_equal_values_written_differently_agree():
    assert counts(judge([claim(amount={"low": "189346000.00", "high": "1.89346E+8"})], [FACT])) == (1, 1, 1)


def test_a_quote_over_several_tagged_figures_cites_the_one_it_states():
    wide = claim(span_start=90, span_end=120)
    second = claim("c2", amount={"stated": "200201", "low": "200201000", "high": "200201000"},
                   period={"fiscal_year": 2023, "start": "2023-01-01", "end": "2023-03-31"}, span_start=90, span_end=120)
    result = judge([wide, second], [FACT, OTHER])
    assert counts(result) == (2, 2, 2) and result["uncited_tags"] == []


def test_two_claims_on_one_tag_cover_it_once_and_a_hidden_tag_is_not_expected():
    hidden = OTHER | {"start": None, "end": None}
    result = judge([claim(), claim("c9", span_start=95)], [FACT, hidden])
    assert counts(result) == (2, 2, 1) and (result["tagged_figures"], result["tagged_not_visible"]) == (1, 1)


def test_an_unspecified_amount_cites_nothing():
    vague = claim()
    vague["atoms"][0]["arguments"]["3"] = {"state": "unspecified"}
    assert counts(judge([vague], [FACT])) == (0, 0, 0)


def test_tags_are_located_in_the_extracted_text():
    html = ('<html><body><p>Revenue was $<ix:nonFraction id="a" name="us-gaap:Revenues">189.3</ix:nonFraction> million.</p>'
            '<table><tr><td>Net loss</td><td>(<ix:nonFraction name="us-gaap:NetIncomeLoss" id="b">4,554</ix:nonFraction>)</td></tr></table>'
            '</body></html>')
    text, spans = locate(html, ["a", "b"])
    assert [text[slice(*spans[i])] for i in ("a", "b")] == ["189.3", "4,554"]
