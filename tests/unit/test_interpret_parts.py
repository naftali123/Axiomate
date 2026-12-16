"""Segment selection, the reply model and the reply store (spec 002, tasks T014-T016)."""
import json

import pytest

import support
from axiomate.documents.html_text import canonical_from_html
from axiomate.documents.segment import segment
from axiomate.errors import AxiomateError
from axiomate.interpret import prompt
from axiomate.interpret.replies import ReplyStore, reply_key
from axiomate.interpret.reply import Reply
from axiomate.interpret.select import request_text, select
from axiomate.registry.registry import load_catalog

TEXT = "\n".join([
    "Results of Operations",                                   # 0 heading
    "(In thousands, except per share amounts)",                # 1
    "\tThree Months Ended March 31,",                          # 2 row
    "\t2024\t2023",                                            # 3 row
    "Total revenues\t189,346\t200,472",                        # 4 row
    "Cost of sales\t50,000\t60,000",                           # 5 row: "sales" is revenue wording
    "Operating expenses\t10,000\t9,000",                       # 6 row: no metric
    "Net income\t4,554\t28,066",                               # 7 row
    "Earnings per share:",                                     # 8
    "Basic\t$\t0.05\t$\t0.32",                                 # 9 row
    "Diluted\t$\t0.05\t$\t0.30",                               # 10 row
    "Overview",                                                # 11 heading
    "We operate in two segments.",                             # 12
    "Our headcount grew by 40 people.",                        # 13 digit, no metric
    "Total revenues decreased by approximately $11.1 million, or 6%.",  # 14
    "Net income improved.",                                    # 15 metric, no digit
])
SEGMENTS = segment(TEXT, "html")


def test_fixture_text_is_segmented_one_line_each():
    assert len(SEGMENTS) == 16


def test_only_segments_with_a_figure_and_a_metric_term_are_selected():
    chosen = [s.index for s in select(TEXT, SEGMENTS)]
    assert chosen == [4, 5, 7, 9, 10, 14]


def test_rows_under_a_per_share_subheading_are_selected_through_it():
    by_index = {s.index: s for s in select(TEXT, SEGMENTS)}
    assert 8 in by_index[9].context and 8 in by_index[10].context


def test_table_row_gets_its_table_heading_and_what_precedes_the_table():
    row = next(s for s in select(TEXT, SEGMENTS) if s.index == 7)
    assert row.context == [0, 1, 2, 3]


def test_sentence_gets_the_nearest_heading_and_the_two_sentences_before_it():
    sentence = next(s for s in select(TEXT, SEGMENTS) if s.index == 14)
    assert sentence.context == [11, 12, 13]


def test_request_text_marks_context_apart_from_the_segment():
    row = next(s for s in select(TEXT, SEGMENTS) if s.index == 7)
    text = request_text(TEXT, SEGMENTS, row)
    context, _, quotable = text.partition("SEGMENT")
    assert "Three Months Ended March 31," in context and "Net income\t4,554\t28,066" in quotable
    assert "Net income" not in context
    assert request_text(TEXT, SEGMENTS, row) == text


def test_selection_never_depends_on_tags():
    html = (support.DOCS / "everi_2024q1_10q.html").read_text(encoding="utf-8")
    text = canonical_from_html(html)
    segments = segment(text, "html")
    chosen = select(text, segments)
    assert 20 < len(chosen) < len(segments) / 2
    assert chosen == select(text, segments)


# -- reply model (data model: Candidate; plan decision 15) ---------------------
CANDIDATE = {
    "quote": "4,554", "quote_occurrence": 1, "predicate": "net_income", "negated": False,
    "places": [
        {"place": 1, "state": "unspecified", "value": None},
        {"place": 2, "state": "given", "value": {"kind": "duration", "fiscal_year": 2024, "fiscal_period": "Q1",
                                                 "start": "2024-01-01", "end": "2024-03-31"}},
        {"place": 3, "state": "given", "value": {"precision": "exact", "low": "4554000", "high": "4554000",
                                                 "stated": "4554", "scale": "thousands", "unit": "currency",
                                                 "currency": "USD"}},
        {"place": 4, "state": "given", "value": "reported"}, {"place": 5, "state": "given", "value": "actual"},
        {"place": 6, "state": "absent", "value": None},
    ],
    "flags": [],
    "assumptions": [{"statement": "Column 1 is the three months ended March 31, 2024", "place": 2},
                    {"statement": "In thousands, per the table heading", "place": 3}],
}


def test_reply_holds_candidates_with_numbered_places():
    label = {"place": 7, "state": "given", "value": {"quote": "Rental revenue"}}
    company = {"place": 1, "state": "given", "value": {"scheme": "cik", "id": "1"}}
    reply = Reply.model_validate({"candidates": [CANDIDATE, {"quote": "x", "predicate": "revenue",
                                                             "places": [label, company],
                                                             "flags": [{"reason": "opinion"}]}]})
    first, second = reply.candidates
    assert first.predicate == "net_income" and first.places[2].place == 3
    assert first.places[2].value.stated == "4554" and first.places[3].value == "reported"
    assert first.places[0].state == "unspecified" and first.assumptions[0].place == 2
    assert second.places[0].value.quote == "Rental revenue" and second.places[1].value.id == "1"
    assert (second.quote_occurrence, second.negated, second.assumptions) == (1, False, [])
    assert second.flags[0].place is None
    assert Reply.model_validate({"candidates": []}).candidates == []


@pytest.mark.parametrize("bad", [
    {},
    {"candidates": "none"},
    {"candidates": [{"predicate": "revenue", "places": []}]},                        # no quote
    {"candidates": [{"quote": "", "predicate": "revenue", "places": []}]},
    {"candidates": [{"quote": "x", "places": []}]},                                   # no predicate
    {"candidates": [CANDIDATE | {"company_cik": "1"}]},                               # a field of the flat form
    {"candidates": [CANDIDATE | {"places": [{"place": 3, "state": "assumed", "value": None}]}]},  # assumed comes from an assumption
    {"candidates": [CANDIDATE | {"places": [{"place": 3, "state": "given", "value": {"stated": "1"}}]}]},  # no value shape
    {"candidates": [CANDIDATE | {"quote_occurrence": 0}]},
])
def test_malformed_reply_is_refused(bad):
    with pytest.raises(ValueError):
        Reply.model_validate(bad)


def test_the_reply_schema_can_be_sent_as_a_structured_output():
    """Structured outputs need every object closed (additionalProperties false) and no open maps."""
    def objects(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                yield node
            for child in node.values():
                yield from objects(child)
        elif isinstance(node, list):
            for child in node:
                yield from objects(child)
    schema = Reply.model_json_schema()
    found = list(objects(schema))
    assert found and all(o.get("additionalProperties") is False and "properties" in o for o in found)


def test_the_instructions_name_the_catalog_they_were_written_for():
    catalog = load_catalog()
    assert prompt.CATALOG_VERSION == catalog.version
    financial = [name for name, p in catalog.predicates.items() if p.domain == "financial"]
    assert financial and all(f"- {name}:" in prompt.INSTRUCTIONS for name in financial)


# -- reply store (plan decisions 12-13) --------------------------------------
def test_key_depends_on_instructions_model_catalog_and_text():
    key = reply_key("1", "model-a", "1", "text")
    assert len(key) == 64 and key == reply_key("1", "model-a", "1", "text")
    assert len({key, reply_key("2", "model-a", "1", "text"), reply_key("1", "model-b", "1", "text"),
                reply_key("1", "model-a", "2", "text"), reply_key("1", "model-a", "1", "text ")}) == 5


def test_reply_is_written_once_and_read_back_unchanged(tmp_path):
    store = ReplyStore(tmp_path / "replies")
    key = reply_key("1", "m", "1", "text")
    assert store.read(key) is None
    record = {"key": key, "instruction_version": "1", "catalog_version": "1", "model": "m", "served_model": "m",
              "request_text": "text",
              "reply": {"candidates": [CANDIDATE]}, "input_tokens": 10, "output_tokens": 5}
    store.write(record)
    assert store.read(key) == record
    assert json.loads((tmp_path / "replies" / f"{key}.json").read_text(encoding="utf-8")) == record
    store.write(record)  # identical: nothing happens
    with pytest.raises(AxiomateError) as raised:
        store.write(record | {"reply": {"candidates": []}})
    assert raised.value.code == "reply_exists"
    assert store.read(key) == record


def test_record_whose_key_does_not_match_its_content_is_refused(tmp_path):
    store = ReplyStore(tmp_path)
    with pytest.raises(AxiomateError):
        store.write({"key": "0" * 64, "instruction_version": "1", "catalog_version": "1", "model": "m", "served_model": "m",
                     "request_text": "text", "reply": {"candidates": []}, "input_tokens": 1, "output_tokens": 1})
