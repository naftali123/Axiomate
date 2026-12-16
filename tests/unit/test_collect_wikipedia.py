"""Offline tests of tools/collect_wikipedia.py (spec 005, plan decision 13) on stored sample responses."""
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import collect_wikipedia as cw  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "wikipedia"


def test_article_order_is_by_title_hash_and_skips_lists_and_disambiguation():
    titles = ["אלפא", "רשימת ערים", "בטא", "בוש (פירושונים)", "גמא"]
    order = cw.article_order(titles)
    assert sorted(order) == [0, 2, 4]
    assert order == sorted(order, key=lambda i: hashlib.sha256(titles[i].encode("utf-8")).hexdigest())


def test_extract_lead_stops_at_the_first_paragraph_with_a_line_break():
    text = "פסקה ראשונה. עוד משפט.\n\nפסקה שנייה.\n\nכותרת \nטקסט הפרק.\n\nפסקה אחרי."
    assert cw.extract_lead(text) == "פסקה ראשונה. עוד משפט.\n\nפסקה שנייה."
    assert cw.extract_lead("רק פסקה אחת.") == "רק פסקה אחת."
    assert cw.extract_lead("נהוג לחלק לשני תחומים:\nתחום א\nתחום ב") == ""
    assert cw.extract_lead("פתיחה של הערך.\n\nהיסטוריה\n\nטקסט הפרק.") == "פתיחה של הערך."


@pytest.mark.parametrize("text", [
    "הוא לא בא.", "ולא בא", "הדלת תיפתח שאם תבוא.", "כשאין כלום", "שאין", "אבל, כך.", "(אך) כך", "וגם כן"
])
def test_cue_true(text):
    assert cw.has_cue(text)


@pytest.mark.parametrize("text", ["אמא הלכה הביתה", "הילד אוכל תפוח", "אזרח טוב", "שלום עולם", "גם כן"])
def test_cue_false(text):
    assert not cw.has_cue(text)


def make(prefix, cue, n):
    word = "לא" if cue else "כן"
    return [{"text": f"{prefix} {i} {word} מילה אחרת", "context": []} for i in range(n)]


def test_draw_balance_cap_quota():
    mixed = [x for pair in zip(make("א", True, 10), make("ב", False, 10)) for x in pair]
    articles = [mixed, mixed]
    drawn = cw.draw(articles, 7)
    assert [len(a) for a in drawn] == [6, 1]
    flat = [s for a in drawn for s in a]
    assert abs(sum(s["has_cue"] for s in flat) - sum(not s["has_cue"] for s in flat)) <= 1
    assert flat[0]["has_cue"]  # cue first on a tie
    assert len(flat) == 7


def test_draw_skips_when_class_ahead_and_is_deterministic():
    articles = [make("א", True, 3)]  # only cue sentences: one taken, no non-cue to balance
    assert [len(a) for a in cw.draw(articles, 10)] == [1]
    assert [len(a) for a in cw.draw([make("א", False, 3)], 10)] == [0]  # a non-cue never goes first
    big = [make("א", True, 8) + make("ב", False, 8)] * 3
    assert cw.draw(big, 12) == cw.draw(big, 12)


@pytest.mark.parametrize("text", [
    "חברות פרטיות ומגן דוד אדום  מעביר סדנאות בבתי הספר.", "אם , המשולש שווה שוקיים והתוצאה מתקבלת.",
    "הוא נולד (בצרפתית: Jean, ; נולד ב-1926) בפריז.", "המכשיר נחשב לאמין מאוד ועמיד בתנאים..",
    "במשולש הנקודה D היא אמצע BC, מתקיים:", "הוא נולד ( 1926) בעיר גדולה מאוד.",
])
def test_a_sentence_with_a_trace_of_dropped_text_is_not_drawn(text):
    assert cw.lead_sentences(text) == []


def test_lead_sentences_filter_and_context():
    lead = "קצר מדי.\n\nזה משפט ראשון ארוך מספיק. זה משפט שני ארוך מספיק. זה משפט שלישי ארוך מספיק."
    items = cw.lead_sentences(lead)
    assert [i["text"] for i in items] == ["זה משפט ראשון ארוך מספיק.", "זה משפט שני ארוך מספיק.",
                                          "זה משפט שלישי ארוך מספיק."]
    assert items[0]["context"] == ["קצר מדי."]
    assert items[2]["context"] == ["זה משפט ראשון ארוך מספיק.", "זה משפט שני ארוך מספיק."]


LONG = "זה משפט {} ארוך מספיק {}."


def article(i, title, cue_words):
    lead = " ".join(LONG.format(n, "לא" if cue else "כן") for n, cue in enumerate(cue_words))
    return {"id": str(100 + i), "url": f"https://he.wikipedia.org/wiki/{title}", "title": title,
            "text": lead + "\n\nכותרת \nטקסט שלא נקרא."}


def test_end_to_end(tmp_path):
    rows = [article(0, "אלפא", [True, False]), article(1, "רשימת ספרים", [True, False]),
            article(2, "בטא", [False, False]), article(3, "גמא", [True, True, False]), article(4, "דלתא", [True])]
    sentences = tmp_path / "sentences.jsonl"
    constructed = json.dumps({"id": "c001", "origin": "constructed", "covers": "plain", "context": [],
                              "text": "דנה קראה את הספר."}, ensure_ascii=False)
    old = json.dumps({"id": "w001", "origin": "wikipedia", "text": "ישן"}, ensure_ascii=False)
    sentences.write_text(constructed + "\n" + old + "\n", encoding="utf-8")
    sources = tmp_path / "sources"

    manifest = cw.collect(rows, 4, sources, sentences)

    order = [rows[i]["title"] for i in cw.article_order([r["title"] for r in rows])]
    assert "רשימת ספרים" not in order
    contributing = [a["title"] for a in manifest["articles"]]
    assert contributing == [t for t in order if t in contributing]
    for entry in manifest["articles"]:
        stored = (sources / entry["file"]).read_bytes()
        row = next(r for r in rows if r["title"] == entry["title"])
        assert stored == row["text"].encode("utf-8") and entry["sha256"] == hashlib.sha256(stored).hexdigest()
    assert json.loads((sources / "manifest.json").read_text(encoding="utf-8")) == manifest
    assert manifest["source"] == cw.SOURCE

    lines = sentences.read_text(encoding="utf-8").splitlines()
    assert lines[0] == constructed
    drawn = [json.loads(line) for line in lines[1:]]
    assert [r["id"] for r in drawn] == ["w001", "w002", "w003", "w004"]
    assert sum(r["has_cue"] for r in drawn) == 2 and all("שלא נקרא" not in r["text"] for r in drawn)
    assert all(isinstance(r["page_id"], int) for r in drawn)
    assert sum(a["sentences_taken"] for a in manifest["articles"]) == 4
    assert cw.collect(rows, 4, tmp_path / "again", tmp_path / "again.jsonl") == manifest | {}


def test_a_quota_that_cannot_be_met_is_an_error(tmp_path):
    with pytest.raises(cw.CollectionError):
        cw.collect([article(0, "אלפא", [True, False])], 10, tmp_path / "s", tmp_path / "s.jsonl")


def test_a_source_file_with_another_hash_is_refused(tmp_path):
    other = tmp_path / "x.parquet"
    other.write_bytes(b"not the file")
    with pytest.raises(cw.CollectionError):
        cw.read_rows(other, cw.SOURCE["sha256"])
