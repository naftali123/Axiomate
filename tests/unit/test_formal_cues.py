"""The cue-word lexicon (spec 005, plan decisions 4–5; task T013)."""
from axiomate.formal.cues import AMBIGUOUS, CUES, FLAG_OF_ROLE, LEXICON_VERSION, NOT_CUES, ROLES, VAV_WORDS
from axiomate.formal.hebrew import normalise, tokens


def test_version_is_a_string():
    assert isinstance(LEXICON_VERSION, str) and LEXICON_VERSION


def test_every_cue_has_a_known_role_and_a_normalised_form():
    for cue in CUES:
        assert cue.role in ROLES, cue
        assert normalise(cue.form) == cue.form, cue
        words = cue.form.split(" ")
        assert all(words) and all("־" not in w[:-1] for w in words), cue


def test_a_prefix_mark_stands_only_on_the_last_word():
    for cue in CUES:
        assert all(not w.endswith("־") for w in cue.form.split(" ")[:-1]), cue


def test_no_form_is_listed_twice():
    forms = [cue.form for cue in CUES]
    assert len(forms) == len(set(forms))


def test_every_flag_role_names_a_flag_and_every_role_is_used():
    assert set(FLAG_OF_ROLE) <= ROLES
    assert {cue.role for cue in CUES} == ROLES


def test_every_not_cue_phrase_holds_a_cue_word():
    words = {w.rstrip("־") for cue in CUES for w in cue.form.split(" ")}
    for phrase in NOT_CUES:
        assert normalise(phrase) == phrase
        assert any(t.norm in words for t in tokens(phrase)), phrase


def test_vav_words_begin_with_vav_and_are_normalised():
    for word in VAV_WORDS:
        assert word.startswith("ו") and normalise(word) == word and len(tokens(word)) == 1


def test_ambiguity_patterns_are_described():
    assert AMBIGUOUS and all(name and description for name, description in AMBIGUOUS)
