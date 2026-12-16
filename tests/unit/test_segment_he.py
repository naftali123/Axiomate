"""Hebrew sentence splitting (spec 005, plan decision 2; task T002).

A sentence ends at `.`, `!` or `?` followed by whitespace, unless the mark is
inside a number, after letters separated by full stops, or inside quotation
marks or brackets. A Hebrew abbreviation takes geresh or gershayim, never a
full stop, so a full stop after one ends the sentence. Gershayim and geresh count in their
Hebrew (״ ׳) and ASCII (" ') forms, and a gershayim between letters is never a
quotation mark. When in doubt, do not split.
"""
import pytest

from axiomate.documents.segmenters import SEGMENTERS
from axiomate.documents.segment_he import SEGMENTER_VERSION, segment


def sentences(text: str) -> list[str]:
    found = segment(text, "text")
    assert all(text[s.start:s.end] == text[s.start:s.end].strip() for s in found)
    return [text[s.start:s.end] for s in found if s.kind == "sentence"]


CASES = [
    # plain ends
    ("ירושלים היא עיר עתיקה. היא נמצאת בהרי יהודה.", ["ירושלים היא עיר עתיקה.", "היא נמצאת בהרי יהודה."]),
    ("האם ירד גשם? כן! הכביש רטוב.", ["האם ירד גשם?", "כן!", "הכביש רטוב."]),
    ("מה?! זה לא ייתכן.", ["מה?!", "זה לא ייתכן."]),
    ("הוא הגיע.\nהיא יצאה.", ["הוא הגיע.", "היא יצאה."]),
    # numbers
    ("הגובה הוא 3.5 מטרים. זה גבוה.", ["הגובה הוא 3.5 מטרים.", "זה גבוה."]),
    ("המדינה קמה ב־1948. היא קטנה.", ["המדינה קמה ב־1948.", "היא קטנה."]),
    ("המחיר עלה ב־2.75%. זה הרבה.", ["המחיר עלה ב־2.75%.", "זה הרבה."]),
    # an abbreviation takes geresh or gershayim, never a full stop: a full stop after one ends the sentence
    ("הם הביאו תפוחים, אגסים וכו'. אחר כך הלכו.", ["הם הביאו תפוחים, אגסים וכו'.", "אחר כך הלכו."]),
    ("הם הביאו תפוחים, אגסים וכו׳. אחר כך הלכו.", ["הם הביאו תפוחים, אגסים וכו׳.", "אחר כך הלכו."]),
    ("גובה המגדל 40 מ'. הוא נבנה מאבן.", ["גובה המגדל 40 מ'.", "הוא נבנה מאבן."]),
    ("ראו עמ' 5 בספר. שם זה כתוב.", ["ראו עמ' 5 בספר.", "שם זה כתוב."]),
    # letters separated by full stops, or a single letter, are an abbreviation
    ("המכשיר נקרא מ.ק. 25 בצבא. הוא ישן.", ["המכשיר נקרא מ.ק. 25 בצבא.", "הוא ישן."]),
    ("יש להציג ת.ז. בכניסה. תודה.", ["יש להציג ת.ז. בכניסה.", "תודה."]),
    ("הספר נכתב בידי י. כהן לפני שנים. הוא נמכר.", ["הספר נכתב בידי י. כהן לפני שנים.", "הוא נמכר."]),
    # gershayim inside a word is not a quotation mark
    ('ד"ר כהן הגיע. הוא רופא.', ['ד"ר כהן הגיע.', "הוא רופא."]),
    ("ד״ר כהן הגיע. הוא רופא.", ["ד״ר כהן הגיע.", "הוא רופא."]),
    ('צה"ל הוקם ב־1948. הוא צבא.', ['צה"ל הוקם ב־1948.', "הוא צבא."]),
    # geresh inside or after a word is not a quotation mark
    ("ג'ירפה אוכלת עלים. היא גבוהה.", ["ג'ירפה אוכלת עלים.", "היא גבוהה."]),
    # quotations and brackets: a mark inside them never ends a sentence (Hebrew has no capitals to tell
    # whether the quotation also ended the outer sentence; when in doubt, do not split)
    ('הוא אמר "אני בא. נתראה." ואז הלך.', ['הוא אמר "אני בא. נתראה." ואז הלך.']),
    ('הוא אמר: "אני בא." היא שתקה.', ['הוא אמר: "אני בא." היא שתקה.']),
    ('הוא אמר: "אני בא". היא שתקה.', ['הוא אמר: "אני בא".', "היא שתקה."]),
    ("הוא אמר: „אני בא. נתראה”. היא שתקה.", ["הוא אמר: „אני בא. נתראה”.", "היא שתקה."]),
    ("הוא אמר: «אני בא. נתראה». היא שתקה.", ["הוא אמר: «אני בא. נתראה».", "היא שתקה."]),
    ("הוא אמר: “אני בא. נתראה”. היא שתקה.", ["הוא אמר: “אני בא. נתראה”.", "היא שתקה."]),
    ("העיר (שנוסדה מזמן. כך נאמר) גדלה. היא יפה.", ["העיר (שנוסדה מזמן. כך נאמר) גדלה.", "היא יפה."]),
    ("(זה ידוע.) הוא הלך.", ["(זה ידוע.) הוא הלך."]),
    # a quotation that never closes: when in doubt, do not split
    ('הוא אמר "אני בא. נתראה. היא שתקה.', ['הוא אמר "אני בא. נתראה. היא שתקה.']),
    # no whitespace after the mark: no split
    ("ראו את www.example.org לפרטים. תודה.", ["ראו את www.example.org לפרטים.", "תודה."]),
]


@pytest.mark.parametrize("text, expected", CASES)
def test_sentence_boundaries(text, expected):
    assert sentences(text) == expected


def test_blank_line_ends_a_block_and_a_short_unended_line_is_a_heading():
    text = "היסטוריה\n\nהעיר נוסדה לפני אלפי שנים. היא גדלה.\n"
    found = segment(text, "text")
    assert [(s.kind, text[s.start:s.end]) for s in found] == [
        ("heading", "היסטוריה"), ("sentence", "העיר נוסדה לפני אלפי שנים."), ("sentence", "היא גדלה.")]


def test_niqqud_does_not_change_the_boundaries():
    text = "שָׁלוֹם לָכֶם. מָה שְׁלוֹמְכֶם?"
    assert sentences(text) == ["שָׁלוֹם לָכֶם.", "מָה שְׁלוֹמְכֶם?"]


def test_the_result_is_a_pure_function_of_the_text():
    text = 'ד"ר כהן אמר: "שלום". היא ענתה.\n\nכותרת\n\nעוד משפט. ועוד אחד!'
    assert segment(text, "text") == segment(text, "text")


def test_it_is_the_segmenter_for_hebrew():
    assert SEGMENTERS["he"] == (SEGMENTER_VERSION, segment)


def test_agreement_with_the_confirmed_wikipedia_boundaries_is_at_least_98_percent():
    """Verification threshold for the Hebrew rules (spec 005, plan decision 2; task T008)."""
    import hashlib
    import json
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root / "tools"))
    from collect_wikipedia import extract_lead

    labels = json.loads((root / "eval" / "formal" / "boundaries" / "labels.json").read_text(encoding="utf-8"))
    assert labels["confirmed_by"] and labels["confirmed_on"]
    total = agreed = 0
    disagreements = []
    for article in labels["articles"]:
        lead = extract_lead((root / "eval" / "formal" / "sources" / article["file"]).read_text(encoding="utf-8"))
        assert hashlib.sha256(lead.encode("utf-8")).hexdigest() == article["lead_sha256"], article["title"]
        produced = {(s.start, s.end, s.kind) for s in segment(lead, "text")}
        for start, end, kind in article["segments"]:
            total += 1
            if (start, end, kind) in produced:
                agreed += 1
            else:
                disagreements.append(f"{article['title']}: {lead[start:end][:90]}")
    assert total >= 200
    assert agreed / total >= 0.98, f"{agreed}/{total}\n" + "\n".join(disagreements)
