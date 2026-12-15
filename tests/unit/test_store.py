"""Foundation of the store: the fixed set of tables, JSON checks, immutability and the canonical export
(spec 001, data model; plan decisions 10, 11, 16, 17)."""
import json
import sqlite3

import pytest

from axiomate.store import db

DOC_ID = "a" * 64
CLAIM_ID = "c" * 64
# The tables of spec 001's data model. Later features add their own records (spec 002: runs and outcomes).
SPEC_001_TABLES = ["document", "segment", "claim", "atom", "argument", "flag", "assumption"]
# Each table with a column that every row has, for the update attempt.
SOME_COLUMN = {"document": "language", "segment": "kind", "claim": "status", "atom": "tense",
               "argument": "state", "flag": "note", "assumption": "statement"}
AMOUNT = '{"currency":"USD","high":"4200000000","low":"4200000000","precision":"exact","scale":"billions",' \
         '"stated":"4.2","unit":"currency"}'


def fill(conn):
    with db.transaction(conn):
        conn.execute(
            "INSERT INTO document (id, kind, language, format, published_on, attributes, registry_version,"
            " original, canonical_text, extractor_version, segmenter_version) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (DOC_ID, "filing", "en", "text", "2025-10-28",
             '{"document_type":"quarterly_report","publisher_cik":"0000000001"}', "1",
             b"Revenue was $4.2 billion.", "Revenue was $4.2 billion.", "1", "1"))
        conn.execute("INSERT INTO segment (document_id, idx, start, end, kind) VALUES (?,?,?,?,?)",
                     (DOC_ID, 0, 0, 25, "sentence"))
        conn.execute(
            "INSERT INTO claim (id, version, catalog_version, document_id, segment_index, span_start, span_end,"
            " quote, said_on, tree, status) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (CLAIM_ID, 1, "1", DOC_ID, 0, 0, 24, "Revenue was $4.2 billion", "2025-10-28", '{"atom":0}',
             "formal-with-assumptions"))
        conn.execute(
            "INSERT INTO atom (claim_id, claim_version, idx, predicate, trigger_start, trigger_end, tense)"
            " VALUES (?,?,?,?,?,?,?)", (CLAIM_ID, 1, 0, "revenue", 0, 7, "none"))
        conn.executemany(
            "INSERT INTO argument (claim_id, claim_version, atom_index, place, state, value, span_start, span_end)"
            " VALUES (?,?,?,?,?,?,?,?)",
            [(CLAIM_ID, 1, 0, 1, "assumed", '{"id":"0000000001","scheme":"cik"}', None, None),
             (CLAIM_ID, 1, 0, 3, "given", AMOUNT, 12, 24),
             (CLAIM_ID, 1, 0, 6, "absent", None, None, None)])
        conn.execute(
            "INSERT INTO flag (claim_id, claim_version, seq, reason, atom_index, place, resolved, note)"
            " VALUES (?,?,?,?,?,?,?,?)", (CLAIM_ID, 1, 0, "implicit_scope", 0, None, 1, None))
        conn.execute(
            "INSERT INTO assumption (claim_id, claim_version, seq, statement, atom_index, place, origin)"
            " VALUES (?,?,?,?,?,?,?)", (CLAIM_ID, 1, 0, "The publisher is the company", 0, 1, "context_store"))


@pytest.fixture
def conn(tmp_path):
    connection = db.connect(tmp_path / "store.sqlite")
    fill(connection)
    yield connection
    connection.close()


def _tables(conn):
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def test_a_new_store_has_the_fixed_tables_and_exports_empty(tmp_path):
    connection = db.connect(tmp_path / "empty.sqlite")
    assert _tables(connection) == set(db.TABLES)
    assert set(SPEC_001_TABLES) <= set(db.TABLES)
    exported = json.loads(db.export(connection))
    assert set(exported) == {"schema_version", *db.TABLES}
    assert exported["schema_version"] == db.SCHEMA_VERSION
    assert all(exported[table] == [] for table in db.TABLES)


def test_every_table_refuses_updates_and_deletes(tmp_path):
    """Every table of the store, whichever feature added it, has both immutability triggers."""
    connection = db.connect(tmp_path / "empty.sqlite")
    triggers = {r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")}
    for table in db.TABLES:
        assert {f"{table}_no_update", f"{table}_no_delete"} <= triggers, table


@pytest.mark.parametrize("table", SPEC_001_TABLES)
def test_updates_are_refused(conn, table):
    column = SOME_COLUMN[table]
    with pytest.raises(sqlite3.DatabaseError, match="immutable"):
        conn.execute(f"UPDATE {table} SET {column} = {column}")


@pytest.mark.parametrize("table", SPEC_001_TABLES)
def test_deletes_are_refused(conn, table):
    with pytest.raises(sqlite3.DatabaseError, match="immutable"):
        conn.execute(f"DELETE FROM {table}")


@pytest.mark.parametrize("sql, values", [
    ("INSERT INTO document (id, kind, language, format, published_on, attributes, registry_version, original,"
     " canonical_text, extractor_version, segmenter_version) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
     ("b" * 64, "filing", "en", "text", "2025-10-28", "{publisher_cik:1}", "1", b"x", "x", "1", "1")),
    ("INSERT INTO claim (id, version, catalog_version, document_id, segment_index, span_start, span_end, quote,"
     " said_on, tree, status) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
     (CLAIM_ID, 2, "1", DOC_ID, 0, 0, 24, "Revenue was $4.2 billion", "2025-10-28", "{atom:0}", "formal")),
    ("INSERT INTO argument (claim_id, claim_version, atom_index, place, state, value) VALUES (?,?,?,?,?,?)",
     (CLAIM_ID, 1, 0, 2, "given", "not json")),
])
def test_json_columns_must_hold_valid_json(conn, sql, values):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(sql, values)


@pytest.mark.parametrize("state, value", [
    ("given", None), ("assumed", None), ("absent", '"reported"'), ("unspecified", '"reported"'), ("known", None)])
def test_argument_value_follows_its_state(conn, state, value):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO argument (claim_id, claim_version, atom_index, place, state, value) VALUES (?,?,?,?,?,?)",
            (CLAIM_ID, 1, 0, 4, state, value))


def test_values_outside_the_schema_are_refused(conn):
    for sql, values in (
        ("INSERT INTO segment (document_id, idx, start, end, kind) VALUES (?,?,?,?,?)",
         (DOC_ID, 1, 25, 30, "paragraph")),
        ("INSERT INTO segment (document_id, idx, start, end, kind) VALUES (?,?,?,?,?)",
         ("f" * 64, 0, 0, 5, "sentence")),
        ("INSERT INTO atom (claim_id, claim_version, idx, predicate, tense) VALUES (?,?,?,?,?)",
         (CLAIM_ID, 1, 1, "revenue", "pluperfect")),
        ("INSERT INTO atom (claim_id, claim_version, idx, predicate, tense) VALUES (?,?,?,?,?)",
         ("d" * 64, 1, 0, "revenue", "none")),
        ("INSERT INTO assumption (claim_id, claim_version, seq, statement, origin) VALUES (?,?,?,?,?)",
         (CLAIM_ID, 1, 1, "s", "oracle")),
    ):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(sql, values)


def test_attributes_can_be_searched_by_json_path(conn):
    row = conn.execute("SELECT id FROM document WHERE json_extract(attributes, '$.publisher_cik') = ?",
                       ("0000000001",)).fetchone()
    assert row[0] == DOC_ID


def test_a_failed_transaction_leaves_nothing_behind(conn):
    with pytest.raises(sqlite3.IntegrityError):
        with db.transaction(conn):
            conn.execute("INSERT INTO segment (document_id, idx, start, end, kind) VALUES (?,?,?,?,?)",
                         (DOC_ID, 1, 25, 30, "sentence"))
            conn.execute("INSERT INTO segment (document_id, idx, start, end, kind) VALUES (?,?,?,?,?)",
                         (DOC_ID, 1, 25, 30, "sentence"))
    assert conn.execute("SELECT count(*) FROM segment").fetchone()[0] == 1


def test_export_is_identical_for_two_independent_stores(tmp_path):
    first, second = db.connect(tmp_path / "one.sqlite"), db.connect(tmp_path / "two.sqlite")
    fill(first)
    fill(second)
    assert db.export(first) == db.export(second)
    exported = json.loads(db.export(first))
    assert exported["document"][0]["original_sha256"] is not None
    assert "original" not in exported["document"][0]
    assert exported["argument"][1]["value"] == AMOUNT


def test_reopening_a_store_keeps_its_contents(tmp_path):
    path = tmp_path / "store.sqlite"
    first = db.connect(path)
    fill(first)
    before = db.export(first)
    first.close()
    assert db.export(db.connect(path)) == before


def test_a_store_of_another_schema_version_is_refused(tmp_path):
    """No migration (plan decision 17): an older store is rebuilt from the repository's data."""
    path = tmp_path / "old.sqlite"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE document (id TEXT)")
    old.execute(f"PRAGMA user_version = {db.SCHEMA_VERSION - 1}")
    old.close()
    with pytest.raises(RuntimeError, match="rebuild"):
        db.connect(path)
