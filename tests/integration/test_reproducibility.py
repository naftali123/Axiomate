"""Determinism of the whole store (spec 001, task T051; SC-005)."""
import json

import support
from axiomate.claims.submit import submit
from axiomate.store import db

FIXTURES = [support.load(p) for p in support.GOOD]


def build(path, fixtures):
    """A full run: ingest every filing, submit every claim, then correct one of them."""
    conn = db.connect(path)
    support.ingest_all(conn)
    first = None
    for fixture in fixtures:
        result = submit(conn, support.submission(conn, fixture))
        if fixture["name"] == "everi_2024q1_net_income":
            first = result.claim_id
    claim = support.submission(conn, support.good("everi_2024q1_net_income"))
    claim["atoms"][0]["arguments"]["3"]["value"]["precision"] = "exact"
    submit(conn, claim, supersedes=first)
    dump = db.export(conn)
    conn.close()
    return dump


def test_two_fresh_runs_give_identical_exports(tmp_path):
    first = build(tmp_path / "a.db", FIXTURES)
    second = build(tmp_path / "b.db", FIXTURES)
    assert first == second
    assert len(json.loads(first)["claim"]) == len(FIXTURES) + 1


def test_order_of_submission_does_not_change_the_export(tmp_path):
    assert build(tmp_path / "a.db", FIXTURES) == build(tmp_path / "b.db", list(reversed(FIXTURES)))


def test_running_everything_again_on_the_same_store_changes_nothing(filings):
    for fixture in FIXTURES:
        submit(filings, support.submission(filings, fixture))
    before = db.export(filings)
    for fixture in FIXTURES:
        assert submit(filings, support.submission(filings, fixture)).created is False
    support.ingest_all(filings)
    assert db.export(filings) == before
