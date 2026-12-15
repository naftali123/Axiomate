"""Story 1 acceptance scenarios and the stage-1 verification checks (task T014)."""
import json
import sqlite3
from pathlib import Path

import pytest

from axiomate.cli import main
from axiomate.documents.ingest import get_document, get_original, get_segment, ingest
from axiomate.errors import AxiomateError
from axiomate.registry.registry import parse_kinds
from axiomate.store import db

DOCS = Path(__file__).resolve().parent.parent / "fixtures" / "documents"
MANIFEST = json.loads((DOCS / "manifest.json").read_text(encoding="utf-8"))


def provenance(entry: dict, **attributes) -> dict:
    filed = entry["filed_on"]
    return {
        "kind": "filing", "language": "en", "format": entry["format"],
        "published_on": f"{filed[:4]}-{filed[4:6]}-{filed[6:]}",
        "attributes": {"publisher_cik": entry["cik"], "document_type": "quarterly_report", **attributes},
    }


@pytest.fixture
def store(tmp_path):
    conn = db.connect(tmp_path / "store.db")
    yield conn
    conn.close()


@pytest.fixture
def text_entry():
    return next(e for e in MANIFEST if e["format"] == "text")


@pytest.fixture
def html_entry():
    return next(e for e in MANIFEST if e["file"] == "everi_2024q1_10q.html")


# Scenario 1: stored with a content hash; every sentence has a stable address.
def test_ingested_document_has_content_hash_and_addressable_segments(store, html_entry):
    data = (DOCS / html_entry["file"]).read_bytes()
    result = ingest(store, data, **provenance(html_entry, fiscal_year=2024, fiscal_period="Q1"))
    assert result.created is True
    assert result.document_id == html_entry["sha256"]
    document = get_document(store, result.document_id)
    assert (document["kind"], document["language"], document["format"]) == ("filing", "en", "html")
    assert document["published_on"] == provenance(html_entry)["published_on"]
    assert document["attributes"] == {"publisher_cik": html_entry["cik"], "document_type": "quarterly_report",
                                      "fiscal_year": 2024, "fiscal_period": "Q1"}
    assert document["registry_version"] == "2"
    assert document["segments"] == result.segments > 100
    assert document["extractor_version"] and document["segmenter_version"]
    for index in (0, 7, result.segments - 1):
        part = get_segment(store, result.document_id, index)
        assert part["index"] == index
        assert part["text"] == document["canonical_text"][part["start"]:part["end"]]
        assert part["kind"] in ("sentence", "table_row", "heading")


@pytest.mark.parametrize("entry", MANIFEST, ids=[e["file"] for e in MANIFEST])
def test_round_trip_and_no_duplicates_for_every_filing(store, entry):
    """Verification: stored text unchanged (100%); three ingestions give one record."""
    data = (DOCS / entry["file"]).read_bytes()
    results = [ingest(store, data, **provenance(entry)) for _ in range(3)]
    assert [r.created for r in results] == [True, False, False]
    assert len({r.document_id for r in results}) == 1 and len({r.segments for r in results}) == 1
    assert get_original(store, results[0].document_id) == data
    assert store.execute("SELECT count(*) FROM document").fetchone()[0] == 1
    assert store.execute("SELECT count(*) FROM segment").fetchone()[0] == results[0].segments


# Scenario 3: missing provenance or attributes are rejected, naming what is missing.
@pytest.mark.parametrize("field", ["kind", "language", "format", "published_on"])
@pytest.mark.parametrize("empty", [None, "", "  "])
def test_missing_provenance_is_rejected_naming_the_field(store, text_entry, field, empty):
    args = provenance(text_entry) | {field: empty}
    with pytest.raises(AxiomateError) as raised:
        ingest(store, (DOCS / text_entry["file"]).read_bytes(), **args)
    assert (raised.value.code, raised.value.field) == ("missing_provenance", field)
    assert store.execute("SELECT count(*) FROM document").fetchone()[0] == 0


@pytest.mark.parametrize("name", ["publisher_cik", "document_type"])
@pytest.mark.parametrize("empty", [None, "", "  ", "absent"])
def test_each_missing_required_attribute_is_named(store, text_entry, name, empty):
    args = provenance(text_entry)
    if empty == "absent":
        del args["attributes"][name]
    else:
        args["attributes"][name] = empty
    with pytest.raises(AxiomateError) as raised:
        ingest(store, (DOCS / text_entry["file"]).read_bytes(), **args)
    assert (raised.value.code, raised.value.field) == ("missing_attribute", f"attributes.{name}")


def test_an_unknown_attribute_is_named(store, text_entry):
    with pytest.raises(AxiomateError) as raised:
        ingest(store, (DOCS / text_entry["file"]).read_bytes(), **provenance(text_entry, colour="red"))
    assert (raised.value.code, raised.value.field) == ("unknown_attribute", "attributes.colour")


@pytest.mark.parametrize("name, value", [
    ("publisher_cik", "ACME"), ("publisher_cik", "12345678901"), ("publisher_cik", 1318568),
    ("document_type", "tweet"), ("fiscal_period", "Q5"), ("fiscal_year", "next"), ("fiscal_year", 1850),
    ("fiscal_year", True), ("fiscal_year", 2024.0),
])
def test_each_attribute_of_the_wrong_type_is_named(store, text_entry, name, value):
    with pytest.raises(AxiomateError) as raised:
        ingest(store, (DOCS / text_entry["file"]).read_bytes(), **provenance(text_entry, **{name: value}))
    assert (raised.value.code, raised.value.field) == ("invalid_attribute", f"attributes.{name}")


def test_integer_attributes_may_be_written_as_text(store, text_entry):
    result = ingest(store, (DOCS / text_entry["file"]).read_bytes(), **provenance(text_entry, fiscal_year="2000"))
    assert get_document(store, result.document_id)["attributes"]["fiscal_year"] == 2000


@pytest.mark.parametrize("change, code, field", [
    ({"kind": "tweet"}, "unknown_kind", "kind"),
    ({"published_on": "12/11/2026"}, "invalid_provenance", "published_on"),
    ({"published_on": "2026-02-30"}, "invalid_provenance", "published_on"),
    ({"format": "pdf"}, "unsupported_format", "format"),
    ({"language": "fr"}, "unsupported_language", "language"),
    ({"attributes": "publisher_cik=1"}, "invalid_attribute", "attributes"),
])
def test_bad_provenance_is_rejected_with_its_code(store, text_entry, change, code, field):
    with pytest.raises(AxiomateError) as raised:
        ingest(store, (DOCS / text_entry["file"]).read_bytes(), **(provenance(text_entry) | change))
    assert (raised.value.code, raised.value.field) == (code, field)


def _kinds_with(**kind):
    return parse_kinds({"version": "t", "kinds": [{
        "kind": "note", "languages": ["en"], "formats": ["text"],
        "attributes": [{"name": "author", "type": "string", "required": True},
                       {"name": "written_on", "type": "date", "required": False}], **kind}]})


def test_a_kind_from_another_registry_is_checked_the_same_way(store):
    kinds = _kinds_with()
    note = {"kind": "note", "language": "en", "format": "text", "published_on": "2026-01-02"}
    result = ingest(store, b"A short note.", **note, attributes={"author": "Dana", "written_on": "2026-01-01"},
                    kinds=kinds)
    document = get_document(store, result.document_id)
    assert document["kind"] == "note" and document["registry_version"] == "t"
    assert document["attributes"] == {"author": "Dana", "written_on": "2026-01-01"}
    with pytest.raises(AxiomateError) as raised:
        ingest(store, b"Another note.", **note, attributes={"author": "Dana", "written_on": "1/1/2026"}, kinds=kinds)
    assert (raised.value.code, raised.value.field) == ("invalid_attribute", "attributes.written_on")
    with pytest.raises(AxiomateError) as raised:
        ingest(store, b"Another note.", **(note | {"format": "html"}), attributes={"author": "Dana"}, kinds=kinds)
    assert (raised.value.code, raised.value.field) == ("unsupported_format", "format")


def test_a_language_with_no_segmenter_is_rejected(store):
    kinds = _kinds_with(languages=["en", "xx"])
    with pytest.raises(AxiomateError) as raised:
        ingest(store, b"Some text.", kind="note", language="xx", format="text", published_on="2026-01-02",
               attributes={"author": "Dana"}, kinds=kinds)
    assert (raised.value.code, raised.value.field) == ("unsupported_language", "language")


def test_bytes_that_are_not_text_are_rejected(store, text_entry):
    with pytest.raises(AxiomateError) as raised:
        ingest(store, b"\xff\xfe\x00binary", **provenance(text_entry))
    assert raised.value.code == "unsupported_format"


def test_document_without_any_text_is_rejected(store, text_entry):
    with pytest.raises(AxiomateError) as raised:
        ingest(store, b" \n\n", **provenance(text_entry))
    assert raised.value.code == "empty_document"


@pytest.mark.parametrize("change, field", [
    ({"published_on": "2001-01-01"}, "published_on"),
    ({"attributes": {"document_type": "annual_report"}}, "attributes.document_type"),
    ({"attributes": {"fiscal_year": 2000}}, "attributes.fiscal_year"),
])
def test_same_bytes_with_different_provenance_is_a_conflict(store, text_entry, change, field):
    data = (DOCS / text_entry["file"]).read_bytes()
    ingest(store, data, **provenance(text_entry))
    args = provenance(text_entry)
    for key, value in change.items():
        if key == "attributes":
            args["attributes"].update(value)
        else:
            args[key] = value
    with pytest.raises(AxiomateError) as raised:
        ingest(store, data, **args)
    assert (raised.value.code, raised.value.field) == ("provenance_conflict", field)
    assert store.execute("SELECT count(*) FROM document").fetchone()[0] == 1


def test_short_cik_is_stored_in_its_ten_digit_form(store, text_entry):
    data = (DOCS / text_entry["file"]).read_bytes()
    short = text_entry["cik"].lstrip("0")
    first = ingest(store, data, **provenance(text_entry, publisher_cik=short))
    again = ingest(store, data, **provenance(text_entry))
    assert again.created is False and again.document_id == first.document_id
    assert get_document(store, first.document_id)["attributes"]["publisher_cik"] == text_entry["cik"]


# Scenario 4: stored text cannot be altered.
def test_stored_text_cannot_be_altered(store, text_entry):
    result = ingest(store, (DOCS / text_entry["file"]).read_bytes(), **provenance(text_entry))
    for statement in ("UPDATE document SET canonical_text = 'x'", "DELETE FROM document",
                      "UPDATE segment SET start = 0", "DELETE FROM segment"):
        with pytest.raises(sqlite3.DatabaseError, match="immutable"):
            store.execute(statement)
    assert get_document(store, result.document_id)["canonical_text"]


# Scenario 5: HTML – visible text stored and addressable, original retrievable.
def test_html_visible_text_is_stored_and_original_is_retrievable(store, html_entry):
    data = (DOCS / html_entry["file"]).read_bytes()
    result = ingest(store, data, **provenance(html_entry))
    document = get_document(store, result.document_id)
    assert document["format"] == "html"
    assert "<div" not in document["canonical_text"] and "Total revenues" in document["canonical_text"]
    assert get_original(store, result.document_id) == data


def test_unknown_document_and_segment_are_not_found(store, text_entry):
    with pytest.raises(AxiomateError) as raised:
        get_document(store, "0" * 64)
    assert raised.value.code == "not_found"
    result = ingest(store, (DOCS / text_entry["file"]).read_bytes(), **provenance(text_entry))
    with pytest.raises(AxiomateError) as raised:
        get_segment(store, result.document_id, result.segments)
    assert raised.value.code == "not_found"


def test_a_failed_ingestion_leaves_nothing_behind(store, text_entry, monkeypatch):
    from axiomate.documents import ingest as module

    def broken(text, fmt):
        raise RuntimeError("boom")

    monkeypatch.setitem(module.SEGMENTERS, "en", ("broken", broken))
    with pytest.raises(RuntimeError):
        ingest(store, (DOCS / text_entry["file"]).read_bytes(), **provenance(text_entry))
    assert store.execute("SELECT count(*) FROM document").fetchone()[0] == 0


# Command line (contract: contracts/cli.md).
def run(capsys, *args):
    code = main(list(args))
    return code, json.loads(capsys.readouterr().out)


def test_command_line_ingest_and_show(tmp_path, capsys, html_entry):
    store_path = str(tmp_path / "cli.db")
    args = ["--db", store_path, "ingest", str(DOCS / html_entry["file"]), "--kind", "filing", "--language", "en",
            "--format", "html", "--published-on", "2024-05-08", "--attr", f"publisher_cik={html_entry['cik']}",
            "--attr", "document_type=quarterly_report", "--attr", "fiscal_year=2024", "--attr", "fiscal_period=Q1"]
    code, first = run(capsys, *args)
    assert code == 0 and first["created"] is True and first["document_id"] == html_entry["sha256"]
    code, second = run(capsys, *args)
    assert code == 0 and second == first | {"created": False}

    code, shown = run(capsys, "--db", store_path, "document", "show", first["document_id"])
    assert code == 0 and shown["segments"] == first["segments"]
    assert shown["attributes"]["fiscal_period"] == "Q1" and shown["attributes"]["fiscal_year"] == 2024
    assert "original" not in shown and shown["canonical_text"]

    code, part = run(capsys, "--db", store_path, "document", "show", first["document_id"], "--segment", "3")
    assert code == 0 and part["index"] == 3
    assert part["text"] == shown["canonical_text"][part["start"]:part["end"]]


def test_command_line_rejections_print_the_error_and_exit_non_zero(tmp_path, capsys, text_entry):
    store_path = str(tmp_path / "cli.db")
    base = ["--db", store_path, "ingest", str(DOCS / text_entry["file"]), "--kind", "filing", "--language", "en",
            "--published-on", "2000-05-12", "--format", "text"]
    code, out = run(capsys, *base, "--attr", "document_type=quarterly_report")
    assert code != 0 and out["error"] == "missing_attribute" and out["field"] == "attributes.publisher_cik"
    assert set(out) == {"error", "field", "message"}
    code, out = run(capsys, *base, "--attr", "publisher_cik")
    assert code != 0 and out["error"] == "schema_invalid" and out["field"] == "attr"
    code, out = run(capsys, "--db", store_path, "document", "show", "0" * 64)
    assert code != 0 and out["error"] == "not_found"


def test_command_line_reads_attributes_from_a_file(tmp_path, capsys, text_entry):
    attributes = tmp_path / "attributes.json"
    attributes.write_text(json.dumps({"publisher_cik": text_entry["cik"], "document_type": "quarterly_report"}))
    code, out = run(capsys, "--db", str(tmp_path / "cli.db"), "ingest", str(DOCS / text_entry["file"]),
                    "--kind", "filing", "--language", "en", "--format", "text", "--published-on",
                    provenance(text_entry)["published_on"], "--attributes", str(attributes))
    assert code == 0 and out["created"] is True and out["document_id"] == text_entry["sha256"]


# --- Hebrew texts (spec 005, T001) -------------------------------------------

HEBREW = {
    "wikipedia": ({"article_title": "ירושלים", "page_id": 1405, "snapshot": "wikimedia/wikipedia 20231101.he"},
                  "ירושלים היא עיר עתיקה. היא נמצאת בהרי יהודה.\n\nהעיר נוסדה לפני אלפי שנים.\n",
                  ["ירושלים היא עיר עתיקה.", "היא נמצאת בהרי יהודה.", "העיר נוסדה לפני אלפי שנים."]),
    "constructed": ({"author": "owner", "purpose": "conditional with two conditions"},
                    "אם יורד גשם והכביש חלק, אז ניסע לאט.\n", ["אם יורד גשם והכביש חלק, אז ניסע לאט."]),
}


@pytest.mark.parametrize("kind", HEBREW)
def test_a_hebrew_text_of_each_kind_is_ingested(store, kind):
    attributes, text, sentences = HEBREW[kind]
    result = ingest(store, text.encode("utf-8"), kind=kind, language="he", format="text", published_on="2026-11-30",
                    attributes=attributes)
    document = get_document(store, result.document_id)
    assert (document["kind"], document["language"], document["attributes"]) == (kind, "he", attributes)
    canonical = document["canonical_text"]
    segments = [get_segment(store, result.document_id, i) for i in range(result.segments)]
    assert all(s["text"] == canonical[s["start"]:s["end"]] for s in segments)
    assert [(s["kind"], s["text"]) for s in segments] == [("sentence", t) for t in sentences]


@pytest.mark.parametrize("kind, missing", [("wikipedia", "article_title"), ("wikipedia", "page_id"),
                                           ("wikipedia", "snapshot"), ("constructed", "author"),
                                           ("constructed", "purpose")])
def test_a_hebrew_text_without_a_required_attribute_is_refused(store, kind, missing):
    attributes, text, _ = HEBREW[kind]
    with pytest.raises(AxiomateError) as raised:
        ingest(store, text.encode("utf-8"), kind=kind, language="he", format="text", published_on="2026-11-30",
               attributes={k: v for k, v in attributes.items() if k != missing})
    assert (raised.value.code, raised.value.field) == ("missing_attribute", f"attributes.{missing}")


def test_a_hebrew_kind_refuses_html_and_english(store):
    attributes, text, _ = HEBREW["constructed"]
    for change, field in (({"format": "html"}, "format"), ({"language": "en"}, "language")):
        with pytest.raises(AxiomateError) as raised:
            ingest(store, text.encode("utf-8"), **({"kind": "constructed", "language": "he", "format": "text",
                                                    "published_on": "2026-11-30", "attributes": attributes} | change))
        assert raised.value.field == field
