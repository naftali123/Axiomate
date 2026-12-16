"""The development / held-out split of the formal evaluation sentences (spec 005, plan decision 14)."""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import split_formal as sf  # noqa: E402

SENTENCES = [json.loads(line) for line in sf.SENTENCES.read_text(encoding="utf-8").splitlines() if line.strip()]
MANIFEST = json.loads(sf.MANIFEST.read_text(encoding="utf-8"))
ARTICLES = MANIFEST["articles"]
SPLITS = json.loads(sf.OUTPUT.read_text(encoding="utf-8"))
HELD_OUT_SENTENCE_IDS = set(SPLITS["held_out"]["sentences"])
HELD_OUT_PAGES = set(SPLITS["held_out"]["articles"])
HELD_OUT_SENTENCES = [s for s in SENTENCES if s["id"] in HELD_OUT_SENTENCE_IDS]
HELD_OUT_SOURCE_FILES = [a["file"] for a in ARTICLES if a["page_id"] in HELD_OUT_PAGES]


def test_every_sentence_is_on_exactly_one_side_and_no_article_is_on_both_sides_and_both_sides_are_non_empty():
    development = set(SPLITS["development"]["sentences"])
    held_out = set(SPLITS["held_out"]["sentences"])
    assert development and held_out and not development & held_out
    assert development | held_out == {s["id"] for s in SENTENCES}
    dev_pages, held_pages = set(SPLITS["development"]["articles"]), set(SPLITS["held_out"]["articles"])
    assert dev_pages and held_pages and not dev_pages & held_pages
    assert dev_pages | held_pages == {a["page_id"] for a in ARTICLES}


def test_stored_split_equals_the_rule_applied_to_the_inputs():
    assert SPLITS == sf.split(SENTENCES, ARTICLES)


def test_every_constructed_covers_category_appears_on_both_sides():
    covers = {s["covers"] for s in SENTENCES if s["origin"] == "constructed"}
    dev_covers = {s["covers"] for s in SENTENCES if s["origin"] == "constructed" and s["id"] not in HELD_OUT_SENTENCE_IDS}
    held_covers = {s["covers"] for s in HELD_OUT_SENTENCES if s["origin"] == "constructed"}
    assert covers == dev_covers == held_covers


def test_held_out_source_files_are_unchanged():
    assert HELD_OUT_SOURCE_FILES
    for article in ARTICLES:
        if article["page_id"] in HELD_OUT_PAGES:
            data = (ROOT / "eval" / "formal" / "sources" / article["file"]).read_bytes()
            assert hashlib.sha256(data).hexdigest() == article["sha256"], article["file"]


def test_held_out_data_is_sealed_from_tests_and_source():
    """No test and no product code, except the evaluation code, may refer to the held-out data."""
    texts = [s["text"] for s in HELD_OUT_SENTENCES]
    names = [f"eval/formal/sources/{name}" for name in HELD_OUT_SOURCE_FILES]
    allowed = {Path(__file__).resolve(), (ROOT / "tests" / "eval").resolve(), (ROOT / "src" / "axiomate" / "evaluate").resolve()}
    offenders = []
    for folder in ("src", "tests"):
        for path in (ROOT / folder).rglob("*.py"):
            resolved = path.resolve()
            if any(resolved == allowed_path or allowed_path in resolved.parents for allowed_path in allowed):
                continue
            text = path.read_text(encoding="utf-8")
            offenders += [f"{path.relative_to(ROOT)}: sentence {sentence}" for sentence in texts if sentence in text]
            offenders += [f"{path.relative_to(ROOT)}: {name}" for name in names if name in text]
    guide = (ROOT / "eval" / "formal" / "guide.md").read_text(encoding="utf-8")
    offenders += [f"eval/formal/guide.md: sentence {s}" for s in texts if s.rstrip(".?!") in guide]
    assert offenders == []
