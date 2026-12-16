"""The cue-word lexicon for Hebrew skeletons (spec 005, plan decisions 4–5 and 10; task T013).

A cue is a word or fixed phrase that signals a connective or a flag. The skeleton builder (plan decision 5) places
connective cues; the gate (plan decision 10) checks that every negation and condition cue in a sentence is used or
flagged, and raises the flags of the flag cues. Written from the development sentences, the guide and the spec's
edge-case list only. Any change to what is listed raises LEXICON_VERSION.

Notation. Forms are normalised (`formal.hebrew.normalise`) and are matched against tokens after removing allowed
prefix letters, longest phrase first. A form whose last word ends in `־` is a prefix of the next token: `כש־` in
«כשיורד», `בתנאי ש־` in «בתנאי שיסיים», `ו־` in «והכביש».
"""
from __future__ import annotations

from dataclasses import dataclass

LEXICON_VERSION = "1"

ROLES = frozenset({
    # connectives (plan decision 5)
    "not",          # negates the atom it stands before
    "not_clause",   # negates the whole clause after it
    "and",          # contrast words too: the contrast is not kept by the logic
    "or",           # inclusive
    "if",           # «אם X (אז) Y», «Y אם X»: X is the antecedent
    "then",         # «אז» after an «אם» clause
    "iff",
    "only_if",      # «Y רק אם X»: Y → X
    "unless",       # «Y אלא אם X»: ¬X → Y
    "on_condition",  # «Y בתנאי ש X»: X → Y
    "when",         # habitual «כש…», «כאשר…»: the clause is the antecedent
    # cues of a relation this version cannot write: the sentence is flagged unparsed_structure
    "unsupported",
    # flag cues (plan decision 10)
    "hedge",        # hedged_or_conditional
    "reported",     # reported_speech
    "quantifier",   # quantified
    "question",     # not_a_statement
    "wish",         # not_a_statement
})

FLAG_OF_ROLE = {
    "hedge": "hedged_or_conditional",
    "reported": "reported_speech",
    "quantifier": "quantified",
    "question": "not_a_statement",
    "wish": "not_a_statement",
    "unsupported": "unparsed_structure",
}


@dataclass(frozen=True)
class Cue:
    form: str
    role: str
    note: str = ""


def _cues(role: str, *forms: str, note: str = "") -> tuple[Cue, ...]:
    return tuple(Cue(form, role, note) for form in forms)


CUES: tuple[Cue, ...] = (
    *_cues("not", "לא", "אין", "אינו", "אינה", "אינם", "אינן", "איני", "אינני", "בלי", "ללא"),
    *_cues("not_clause", "לא נכון ש־", "אין זה נכון ש־"),
    *_cues("and", "ו־", "וגם", "וכן", "אבל", "אך", "אולם", "ואילו", "למרות ש־", "אף על פי ש־", "אם כי", "בעוד ש־",
           note="contrast and concession are «and»"),
    *_cues("or", "או", "או ש־"),
    *_cues("if", "אם"),
    *_cues("then", "אז"),
    *_cues("iff", "אם ורק אם"),
    *_cues("only_if", "רק אם"),
    *_cues("unless", "אלא אם", "אלא אם כן"),
    *_cues("on_condition", "בתנאי ש־"),
    *_cues("when", "כש־", "כאשר",
           note="«כאשר» inside a sentence often means «whereby» (w011, w012, w110): see AMBIGUOUS"),
    *_cues("unsupported", "מכיוון ש־", "כיוון ש־", "בשל", "בגלל", "בזכות", "לכן", "על כן",
           note="cause: no connective for it in this version"),
    *_cues("unsupported", "על מנת", "כדי", note="purpose: no connective for it in this version"),
    *_cues("unsupported", "לאחר ש־", "אחרי ש־", "לפני ש־", note="order in time: no connective for it in this version"),
    *_cues("unsupported", "ככל ש־", note="proportion (w118): no connective for it in this version"),
    *_cues("hedge", "כנראה", "ייתכן", "אולי", "צריך", "צריכה", "צריכים", "חייב", "חייבת", "חייבים", "יכול", "יכולה",
           "יכולים", "יכולות", "עשוי", "עשויה", "עשויים", "עלול", "עלולה", "עלולים", "ניתן", "אפשר", "מותר"),
    *_cues("reported", "אמר", "אמרה", "אמרו", "טען", "טענה", "טענו", "לדבריו", "לדבריה", "לדברי", "לפי", "שיערו",
           "התבטא", "נחשב", "נחשבת", "נחשבו", "נחשבים",
           note="«נחשב» (is considered) reports a judgement held by others"),
    *_cues("quantifier", "כל", "אף", "אף אחד", "שום", "רוב", "חלק מ־", "כמה", "רבים", "רבות", "מעט", "מקצת",
           "מספר", "בדרך כלל", "לעיתים", "לעיתים קרובות", "לרוב", "בעיקר",
           note="«מספר» before a noun with the article is «the number of», not a quantifier (w022)"),
    *_cues("question", "האם", "מתי", "מי", "איפה", "היכן", "למה", "מדוע", "כיצד", "איך",
           note="only as the first word of a sentence that ends in «?»"),
    *_cues("wish", "הלוואי"),
)

# Fixed phrases in which a cue word is not a cue (development sentences). Matched before the cues.
NOT_CUES: dict[str, str] = {
    "על אם הדרך": "idiom «on the main road» (w007)",
    "השאלה אם": "«the question whether»: an embedded question, not a condition (w025)",
    "ללא ספק": "«without doubt»: an adverb, not a negation (w097)",
    "למרות זאת": "refers to the previous sentence; joins nothing inside this one (w079, w103)",
}

# Words that begin with a ו of their own: the ו is not the conjunction (plan decision 4).
VAV_WORDS = frozenset({
    "ועדה", "ורד", "ויכוח",
    "וריאציות", "וריצלה", "וירוס", "ונוס", "ויינהאוס", "וונגוט", "ווייט", "וויטוויקי",
})

# Patterns with two reasonable readings: the sentence is flagged ambiguous_scope (plan decision 5).
AMBIGUOUS: tuple[tuple[str, str], ...] = (
    ("not then and", "a negation followed by «ו» whose second side has no subject of its own: «הוא לא בא ודיבר»"),
    ("not then or", "a negation followed by «או» whose second side has no subject of its own: «הם לא שילמו או חתמו»"),
    ("when inside", "«כאשר» not at the start of a sentence: a condition or «whereby» (w011, w012, w110)"),
)
