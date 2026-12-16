"""Hebrew normalisation, tokens and prefix letters (spec 005, plan decisions 3–4; task T010).

The interface of `axiomate.formal.hebrew`:

- `normalise(text) -> str`: removes niqqud and cantillation (U+0591–U+05BD, U+05BF, U+05C1–U+05C2, U+05C4–U+05C5,
  U+05C7; the punctuation in that block – maqaf U+05BE, paseq U+05C0, sof pasuq U+05C3, nun hafukha U+05C6 – is
  kept), maps the ASCII `"` to `״` and `'` to `׳`, and changes nothing else: final letters stay as written.
- `tokens(text) -> list[Token]`: the words of a stored text, in order. `Token(start, end, text, norm)`, where
  `text == stored[start:end]` and `norm == normalise(text)`. A token is a maximal run of letters (Hebrew with its
  marks, or Latin) and digits. Inside it may stand a geresh or gershayim between two letters (`צה"ל`, `ג'ירפה`), a
  geresh or gershayim after a letter at its end (`וכו'`, `מס׳`), and a `.` or `,` between two digits (`3.5`,
  `340,000`). Everything else separates tokens and is not part of any: whitespace, punctuation, quotation marks,
  brackets, maqaf and hyphen.
- `readings(word, vav_words=frozenset()) -> list[tuple[str, str]]`: the ways to read a normalised word as
  (prefix, stem). The first is `("", word)`. The others remove a prefix of prefix letters in an order Hebrew allows:
  an optional `ו`, then optionally `ש` or `כש`, then optionally one of `ב`, `כ`, `ל`, `מ`, then optionally `ה`
  (the article is written only at the start or after `ו`, `ש` or `מ`, never after `ב`, `כ`, `ל`). A prefix has at
  most three letters and the stem at least two. A word in `vav_words` (a word that begins with `ו` of its own,
  such as `ועדה`) is never read with a prefix that starts with that `ו`.
"""
import pytest

from axiomate.formal.hebrew import Token, normalise, readings, tokens


# normalisation

def test_niqqud_and_cantillation_are_removed():
    assert normalise("תַּקינות פּוֹלִיטִית") == "תקינות פוליטית"
    assert normalise("כלוֹבִיס") == "כלוביס"
    assert normalise("בְּרֵאשִׁ֖ית") == "בראשית"


def test_punctuation_of_the_hebrew_block_is_kept():
    assert normalise("ב־1948") == "ב־1948"
    assert normalise("ארץ׃ אחת") == "ארץ׃ אחת"


def test_ascii_quotes_become_gershayim_and_geresh():
    assert normalise('צה"ל') == "צה״ל"
    assert normalise("ג'ירפה") == "ג׳ירפה"
    assert normalise("צה״ל וג׳ירפה") == "צה״ל וג׳ירפה"


def test_final_letters_are_kept():
    assert normalise("מלך ים ארץ עם קוף") == "מלך ים ארץ עם קוף"


def test_text_without_marks_is_unchanged():
    text = "הוא לא בא לפגישה, אבל שלח מכתב."
    assert normalise(text) == text


# tokens

def words(text: str) -> list[str]:
    found = tokens(text)
    for t in found:
        assert isinstance(t, Token)
        assert text[t.start:t.end] == t.text
        assert t.norm == normalise(t.text)
    return [t.text for t in found]


def test_offsets_refer_to_the_stored_text_even_with_niqqud():
    text = "וְהַכְּבִישׁ חָלָק."
    found = tokens(text)
    assert [(t.start, t.end) for t in found] == [(0, 12), (13, 18)]
    assert [t.norm for t in found] == ["והכביש", "חלק"]


def test_punctuation_and_quotation_marks_are_not_tokens():
    assert words('הוא אמר: "שלום", והלך.') == ["הוא", "אמר", "שלום", "והלך"]
    assert words("(בערך 466 – 511)") == ["בערך", "466", "511"]
    assert words("„כן“ «לא»") == ["כן", "לא"]


def test_gershayim_and_geresh_inside_or_after_a_word_belong_to_it():
    found = tokens('צה"ל הוקם. ג\'ירפה אכלה וכו\'. מס׳ 5')
    assert [t.text for t in found] == ['צה"ל', "הוקם", "ג'ירפה", "אכלה", "וכו'", "מס׳", "5"]
    assert [t.norm for t in found] == ["צה״ל", "הוקם", "ג׳ירפה", "אכלה", "וכו׳", "מס׳", "5"]


def test_maqaf_and_hyphen_separate_tokens():
    assert words("ב־1948 פיזיקאי גרמני-יהודי") == ["ב", "1948", "פיזיקאי", "גרמני", "יהודי"]


def test_numbers_keep_their_decimal_point_and_thousands_comma():
    assert words("3.5 מטרים ו־340,000 תושבים.") == ["3.5", "מטרים", "ו", "340,000", "תושבים"]


def test_latin_words_are_tokens():
    assert words("IOS או Internetworking Operating System") == ["IOS", "או", "Internetworking", "Operating", "System"]


# prefix letters

def splits(word: str, vav_words: frozenset[str] = frozenset()) -> set[tuple[str, str]]:
    found = readings(word, vav_words)
    assert found[0] == ("", word)
    assert len(found) == len(set(found))
    return set(found)


@pytest.mark.parametrize("word, reading", [
    ("והכביש", ("ו", "הכביש")),
    ("והכביש", ("וה", "כביש")),
    ("שהמחירים", ("שה", "מחירים")),
    ("כשיורד", ("כש", "יורד")),
    ("וכשהגיע", ("וכש", "הגיע")),
    ("שבבית", ("שב", "בית")),
    ("ומהבית", ("ומה", "בית")),
    ("לירושלים", ("ל", "ירושלים")),
    ("בתנאי", ("ב", "תנאי")),
    ("ושלא", ("וש", "לא")),
    ("שלא", ("ש", "לא")),
    ("מהשוק", ("מה", "שוק")),
])
def test_allowed_prefixes_are_removed(word, reading):
    assert reading in splits(word)


@pytest.mark.parametrize("word, reading", [
    ("בהבית", ("בה", "בית")),      # the article is not written after ב
    ("להבית", ("לה", "בית")),
    ("הובית", ("הו", "בית")),      # ו never follows ה
    ("בשבית", ("בש", "בית")),      # ש never follows ב
    ("לבבית", ("לב", "בית")),      # two prepositions
    ("וכשהילד", ("וכשה", "ילד")),  # four letters
    ("של", ("ש", "ל")),            # the stem would have one letter
])
def test_disallowed_prefixes_are_not_removed(word, reading):
    assert reading not in splits(word)


def test_a_word_too_short_for_a_prefix_has_only_itself():
    assert readings("של") == [("", "של")]
    assert readings("לא") == [("", "לא")]


def test_a_word_on_the_vav_list_keeps_its_vav():
    assert ("ו", "עדה") in splits("ועדה")
    kept = splits("ועדה", frozenset({"ועדה"}))
    assert not any(prefix.startswith("ו") for prefix, _ in kept)


def test_the_vav_list_does_not_stop_other_prefixes():
    assert ("ב", "ועדה") in splits("בועדה", frozenset({"ועדה"}))


def test_readings_are_deterministic():
    assert readings("וכשהגיע") == readings("וכשהגיע")
