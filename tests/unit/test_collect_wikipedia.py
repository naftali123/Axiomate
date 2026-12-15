"""Offline tests of tools/collect_wikipedia.py (spec 005, plan decision 13) on stored sample responses."""
import hashlib
import json
import sys
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import collect_wikipedia as cw  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "wikipedia"


def test_extract_links():
    html = ('<p><a href="/wiki/%D7%A7%D7%95%D7%91%D7%A5:a.png">x</a> <a href="/wiki/%D7%90%D7%9C%D7%A4%D7%90">א</a> '
            '<a href="/wiki/%D7%91%D7%98%D7%90" class="mw-redirect">תווית</a> '
            '<a href="/wiki/%D7%90%D7%9C%D7%A4%D7%90#%D7%97">שוב</a> <a href="https://en.wikipedia.org/wiki/G">G</a> '
            '<a href="#cite">[1]</a> <a href="/w/index.php?title=x&amp;redlink=1" class="new">אדום</a> '
            '<a href="/wiki/%D7%96" class="new">אדום</a> <a href="/wiki/%D7%92%D7%9E%D7%90_%D7%91#%D7%A1">ג</a> '
            '<a href="/wiki/%D7%91%D7%98%D7%90">שוב</a></p>'
            '<table class="navbox"><tr><td><a href="/wiki/%D7%94%D7%90">ניווט</a></td></tr></table>')
    assert cw.extract_links(html) == ["אלפא", "בטא", "גמא ב"]


LEAD_HTML = (
    '<div class="mw-parser-output"><style>.x{}</style><div class="noprint"><p>הערת שוליים שלא נכללת.</p></div>'
    '<p class="mw-empty-elt"></p><p>הראשון <b>מודגש</b> כאן.<sup class="reference"><a>[1]</a></sup>\n  עוד   טקסט.'
    '<span class="mw-ref reference">[2]</span></p>'
    '<table><tr><td><p>בתוך טבלה.</p></td></tr></table><p>השני<br/>נמשך כאן.</p>'
    '<div class="mw-heading mw-heading2"><h2>כותרת</h2></div><p>אחרי הכותרת.</p></div>'
)


def test_extract_lead():
    assert cw.extract_lead(LEAD_HTML) == "הראשון מודגש כאן. עוד טקסט.\n\nהשני נמשך כאן."


def test_extract_lead_stops_at_bare_h2():
    assert cw.extract_lead("<p>לפני.</p><h2>כותרת</h2><p>אחרי.</p>") == "לפני."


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


def test_lead_sentences_filter_and_context():
    lead = "קצר מדי.\n\nזה משפט ראשון ארוך מספיק. זה משפט שני ארוך מספיק. זה משפט שלישי ארוך מספיק."
    items = cw.lead_sentences(lead)
    assert [i["text"] for i in items] == ["זה משפט ראשון ארוך מספיק.", "זה משפט שני ארוך מספיק.",
                                          "זה משפט שלישי ארוך מספיק."]
    assert items[0]["context"] == ["קצר מדי."]
    assert items[2]["context"] == ["זה משפט ראשון ארוך מספיק.", "זה משפט שני ארוך מספיק."]


def test_polite_request_backoff_and_giveup():
    sleeps, calls = [], []

    def flaky(params):
        calls.append(params)
        if len(calls) < 3:
            raise urllib.error.HTTPError("u", 429, "Too Many", {}, None)
        return b'{"ok": 1}'

    assert cw.polite_request(flaky, {}, sleeps.append, {"used": True}) == b'{"ok": 1}'
    assert sleeps == [1.0, 2.0, 4.0]

    def lagged(params):
        return b'{"error": {"code": "maxlag"}}'

    with pytest.raises(cw.CollectionError):
        cw.polite_request(lagged, {}, lambda s: None, {})


def test_end_to_end(tmp_path):
    requests = []

    def fake_fetch(params):
        requests.append(params)
        if params["page"] == cw.DEFAULT_PAGE:
            return (FIXTURES / "page.json").read_bytes()
        index = ["אלפא", "בטא", "גמא", "דלתא"].index(params["page"]) + 1
        return (FIXTURES / f"{index:03d}.json").read_bytes()

    sentences = tmp_path / "sentences.jsonl"
    constructed = json.dumps({"id": "c001", "origin": "constructed", "covers": "plain", "context": [],
                              "text": "דנה קראה את הספר."}, ensure_ascii=False)
    old = json.dumps({"id": "w001", "origin": "wikipedia", "text": "ישן"}, ensure_ascii=False)
    sentences.write_text(constructed + "\n" + old + "\n", encoding="utf-8")
    sources = tmp_path / "sources"

    manifest = cw.collect(fake_fetch, cw.DEFAULT_PAGE, 4, sources, sentences, "2026-12-15", sleep=lambda s: None)

    assert [r["page"] for r in requests] == [cw.DEFAULT_PAGE, "אלפא", "בטא", "גמא"]  # stopped at the quota
    assert manifest["page_revision_id"] == 4001 and manifest["page_resolved_title"] == "פורטל:ערכים מומלצים"
    assert [a["title"] for a in manifest["articles"]] == ["אלפא", "בטא", "גמא"]
    for entry in manifest["articles"]:
        stored = (sources / entry["file"]).read_bytes()
        assert entry["sha256"] == hashlib.sha256(stored).hexdigest()
    assert (sources / "page.json").read_bytes() == (FIXTURES / "page.json").read_bytes()
    assert (sources / "001.json").read_bytes() == (FIXTURES / "001.json").read_bytes()
    assert json.loads((sources / "manifest.json").read_text(encoding="utf-8")) == manifest

    lines = sentences.read_text(encoding="utf-8").splitlines()
    assert lines[0] == constructed
    rows = [json.loads(line) for line in lines[1:]]
    assert all(r["origin"] == "wikipedia" and r["text"] != "ישן" for r in rows)
    assert [r["id"] for r in rows] == ["w001", "w002", "w003", "w004"]
    assert sum(a["sentences_taken"] for a in manifest["articles"]) == 4
    assert rows[0]["article"] == "אלפא" and rows[0]["revision_id"] == 101
    texts = " ".join(r["text"] for r in rows)
    assert "שאסור" not in texts and "טבלה" not in texts and "[1]" not in texts
    assert sum(r["has_cue"] for r in rows) == 2
    assert len(rows[0]["context"]) == 1 and rows[1]["context"][0] == rows[0]["text"] and len(rows[1]["context"]) == 2
