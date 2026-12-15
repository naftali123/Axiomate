# Labelling guide: formulas for Hebrew sentences (spec 005)

This guide says how to write the confirmed label of an evaluation sentence.
It is written before any label, rule or prompt exists (plan decision 15). A
label is drafted by a person, a script or a model, and counts only once the
owner confirms or corrects it. Held-out labels are confirmed without seeing
the system's output.

A label says what the sentence asserts, read as a careful reader would, not
what the rules or the model can currently do. Where the system cannot
represent the reading (a quantifier, a question), the right label is a flag.

## 1. What a label is

A label is either:

- **a formula**: a skeleton of connectives over atom spans, and one atom for
  each span; or
- **a flag**: one or more reason codes saying why the sentence is not
  formalized. A flag label may also give the skeleton and atoms when they are
  clear (for example a hedged sentence), so that they can be measured too.

When a sentence has two reasonable readings, label it as a flag
(`ambiguous_scope`), even if one reading seems likelier.

## 2. File format

One JSON file per sentence, `eval/formal/gold/<id>.json`, where `<id>` is the
sentence id in `eval/formal/sentences.jsonl`.

```json
{
  "id": "c001",
  "label": "formula",
  "skeleton": {"op": "implies", "cue": ["אם", "אז"], "args": [
    {"op": "and", "cue": ["[ו]הכביש"], "args": [{"span": "יורד גשם"}, {"span": "הכביש חלק"}]},
    {"span": "ניסע לאט"}]},
  "atoms": [
    {"span": "יורד גשם", "predicate": "rain", "trigger": "יורד גשם", "places": {"1": "absent"}},
    {"span": "הכביש חלק", "predicate": "slippery", "trigger": "חלק", "places": {"1": {"quote": "הכביש"}}},
    {"span": "ניסע לאט", "predicate": "travel_slowly", "trigger": "ניסע לאט",
     "places": {"1": {"assumed": "we: the speaker and the people travelling with them"}, "2": "absent"}}
  ],
  "flags": [],
  "drafted_by": "model",
  "confirmed_by": "owner",
  "confirmed_on": "2026-12-20",
  "note": ""
}
```

| Field | Content |
|---|---|
| `label` | `formula` or `flag` |
| `skeleton` | The connective tree (section 3). Required for `formula`; optional for `flag` |
| `atoms` | One per leaf of the skeleton, in the order the leaves appear in the sentence (section 4) |
| `flags` | Each `{"reason": …}`, with `"atom": i` and `"place": n` when it concerns one atom or place. Required (non-empty) for `flag` |
| `drafted_by` | `owner`, `script` or `model` |
| `confirmed_by`, `confirmed_on` | Set only by the owner. A label without them does not count |
| `note` | Optional: why a hard case was labelled this way |

**Spans are written as quotes.** A quote must occur exactly once in the
sentence. When the words occur more than once, or the span is part of a word,
write a longer quote and put the span itself in square brackets:
`"[ו]הכביש"` is the letter ו at the start of «והכביש»; `"[לא] בא ודיבר"` is
the «לא» before «בא». Code turns quotes into offsets; nobody writes offsets
by hand.

## 3. The skeleton

The skeleton is the logical structure of the sentence: which statements it
makes and how they are joined.

- A leaf is `{"span": quote}`: the words of one simple statement, without the
  cue words around it.
- A connective is `{"op": …, "cue": [quotes], "args": [...]}`. Every
  connective names the cue words that express it (FR-027). A reading that
  needs a connective with no cue word in the sentence cannot be written: label
  it as a flag.
- Operators: `not` (one argument), `and`, `or` (two or more), `implies` (two:
  antecedent first, then consequent), `iff` (two).
- `or` is inclusive. Natural language often leaves open whether «או» excludes
  both; read it as inclusive unless the sentence says that only one can hold
  («או … או …, אבל לא שניהם», «רק אחד מ…»). Such a sentence needs a
  connective that has no cue, so it is labelled `unparsed_structure`.
- A negation covers the atom it stands before («לא בא» negates «בא»).
  «לא נכון ש» negates the whole clause after it.
- Contrast words («אבל», «אך», «אולם», «ואילו», «למרות ש») are `and`: the
  contrast is not kept by the logic.
- A habitual or generic «כש…» / «כאשר …» («כשיורד גשם הכביש חלק») is
  `implies`, with the «כש» clause as antecedent: the formula has no time
  variables, so "whenever A, B" and "if A then B" are the same formula.
- Keep double negation as written: `not(not(A))`. Equivalence is decided by
  the solver.

### One example per connective

**not** – «הוא לא בא לפגישה»
```json
{"op": "not", "cue": ["לא"], "args": [{"span": "בא לפגישה"}]}
```

**and** – «דנה קראה את הספר ויוסי כתב מכתב»
```json
{"op": "and", "cue": ["[ו]יוסי"], "args": [{"span": "דנה קראה את הספר"}, {"span": "יוסי כתב מכתב"}]}
```

**and (contrast)** – «הוא עייף אבל הוא ממשיך לעבוד»
```json
{"op": "and", "cue": ["אבל"], "args": [{"span": "הוא עייף"}, {"span": "הוא ממשיך לעבוד"}]}
```

**or** – «נלך לים או נישאר בבית»
```json
{"op": "or", "cue": ["או"], "args": [{"span": "נלך לים"}, {"span": "נישאר בבית"}]}
```

**implies, condition first** – «אם יירד גשם, נישאר בבית» (with or without «אז»)
```json
{"op": "implies", "cue": ["אם"], "args": [{"span": "יירד גשם"}, {"span": "נישאר בבית"}]}
```

**implies, condition after** – «נישאר בבית אם יירד גשם»: the antecedent is
still the condition.
```json
{"op": "implies", "cue": ["אם"], "args": [{"span": "יירד גשם"}, {"span": "נישאר בבית"}]}
```

**implies, «בתנאי ש»** – «הוא יקבל את הפרס בתנאי שיסיים את העבודה»
```json
{"op": "implies", "cue": ["בתנאי ש"], "args": [{"span": "יסיים את העבודה"}, {"span": "הוא יקבל את הפרס"}]}
```

**implies, «רק אם»** – «נצא לטיול רק אם יהיה מזג אוויר טוב»: Y only if X
is Y → X.
```json
{"op": "implies", "cue": ["רק אם"], "args": [{"span": "נצא לטיול"}, {"span": "יהיה מזג אוויר טוב"}]}
```

**implies, «אלא אם»** – «נצא לטיול אלא אם יירד גשם»: Y unless X is ¬X → Y.
The «אלא אם» cue carries both the negation and the condition.
```json
{"op": "implies", "cue": ["אלא אם"], "args": [
  {"op": "not", "cue": ["אלא אם"], "args": [{"span": "יירד גשם"}]},
  {"span": "נצא לטיול"}]}
```

**iff** – «הדלת נפתחת אם ורק אם מקישים את הקוד»
```json
{"op": "iff", "cue": ["אם ורק אם"], "args": [{"span": "הדלת נפתחת"}, {"span": "מקישים את הקוד"}]}
```

**double negation** – «לא נכון שהוא לא בא»
```json
{"op": "not", "cue": ["לא נכון ש"], "args": [
  {"op": "not", "cue": ["[לא] בא"], "args": [{"span": "בא"}]}]}
```

## 4. Atoms

For each leaf, one atom:

- `span`: the leaf's quote, exactly as in the skeleton.
- `predicate`: a predicate id from the catalog (`registry/catalog.json`,
  domain `general`). Until the general predicates are written (task T012),
  drafts may use a descriptive English id; the owner's confirmation then
  maps it to a catalog id. If no catalog predicate fits, do not stretch one:
  flag `unknown_predicate` on that atom.
- `trigger`: the word or words inside the span that express the predicate
  (the verb, adjective or noun), as a quote. Tense comes from the trigger and
  is not written in the label.
- `places`: one entry for each place of the predicate, keyed by number:
  - `{"quote": …}`: the words of the sentence that fill the place. Inside the
    span, not overlapping the trigger or another argument. Leave out prefix
    letters that belong to the grammar («ב», «ל», «מ» as prepositions: in «נסע
    לירושלים» the destination is «ירושלים»).
  - `{"assumed": statement}`: the place is filled by something that is not a
    word of the sentence: the subject inside a verb («ניסע» → "we"), or the
    referent of a pronoun («הוא» → "דוד בן־גוריון, named in the previous
    sentence"). Write who or what it is and where it comes from.
  - `"absent"`: an optional place the sentence does not fill.
  - `"unspecified"`: a required place the sentence does not fill and no
    assumption can fill. Add a flag on that place (usually
    `unresolved_reference`).

Do not guess: when the referent of a pronoun is not in the sentence or the
two sentences before it, write `"unspecified"` with `unresolved_reference`.

### Worked example (full)

«אם יורד גשם והכביש חלק, אז ניסע לאט» – the example of section 2:

- «יורד גשם»: `rain`; its only place (where) is not said → `absent`.
- «הכביש חלק»: `slippery`; surface «הכביש» (without the ו that is the cue).
- «ניסע לאט»: `travel_slowly`; traveller is the subject inside «ניסע» →
  assumed "we"; destination not said → `absent`.

## 5. Flags

Each flag below gives its code, when to use it, and an example. A flag that
concerns one atom or place says so with `atom` and `place`.

| Code | Use when | Example |
|---|---|---|
| `unparsed_structure` | The structure cannot be written with cue-carrying connectives: two clauses joined by a comma or nothing, exclusive or, a cue whose role is unclear | «הגענו מאוחר, הסרט התחיל» |
| `ambiguous_scope` | Two reasonable readings of a negation or connective's scope | «הוא לא בא ודיבר» (did he not come and speak, or not come but speak?) |
| `coordinated_argument` | «ו» or «או» joins two arguments of one predicate, not two statements | «דנה ויוסי הלכו לים» |
| `quantified` | A quantifier: «כל», «אף», «חלק מ», «רוב», «כמה», «אף אחד» | «כל הילדים הלכו לים» |
| `unknown_predicate` | No catalog predicate expresses an atom (on that atom) | «הוא ניגן בצ'לו» when the catalog has no predicate for playing an instrument |
| `unresolved_reference` | A required place points to something the sentence and its two preceding sentences do not identify (on that place) | «היא הגיעה» with no woman named before |
| `hedged_or_conditional` | A hedge or modal: «אולי», «כנראה», «ייתכן ש», «צריך», «חייב», «יכול» | «כנראה שהוא יגיע מחר» |
| `reported_speech` | The sentence reports what someone said or believes: «אמר ש», «טען ש», «לדבריו», «לפי» | «השר אמר שהמחירים יירדו» |
| `opinion` | A judgement of value rather than a fact | «זה הסרט הטוב ביותר שנעשה» |
| `figurative` | The words are not meant literally | «הוא שבר את הקרח בפגישה» |
| `underspecified_time` | The time is essential to what is asserted but not given | «הוא היה ראש הממשלה» with no time anywhere in reach |
| `vague_quantity` | An amount that cannot be pinned down is essential to the claim | «הרבה אנשים הגיעו» |
| `not_a_statement` | A question, command or wish | «האם הוא בא?», «סגור את הדלת», «הלוואי שיירד גשם» |

`implicit_scope`, `unmapped_metric` and `missing_background` belong to the
financial domain and are not used here.

### Notes on hard cases

- **Presupposition** («הוא הפסיק לעשן»): label what is asserted (he stopped
  smoking: one atom, predicate "stop doing", with what he stopped as an
  argument). The presupposition (he used to smoke) is not added.
- **Reported speech**: the label is the flag `reported_speech`; give the
  skeleton and atoms of the report itself (who said what) when they are clear.
- **Hedge or modal inside one clause of a compound**: flag it on that atom.
- **Question, command, wish**: `not_a_statement` only; no skeleton.
- **A sentence with no predicate in the catalog at all**: `unknown_predicate`
  on each atom; the skeleton is still given.
- **A pronoun whose referent is in the context** (the two preceding
  sentences): `assumed`, naming the referent and the sentence it comes from.
  This is not a flag.

## 6. Checking a label before confirming it

1. Every quote occurs exactly once (with brackets where needed).
2. The skeleton has one leaf per atom, and every connective names its cue.
3. No cue word of negation or condition in the sentence is left unused
   unless a flag explains it.
4. Each argument is inside its atom's span and does not overlap the trigger
   or another argument.
5. Every required place is filled, assumed, or unspecified with a flag.
6. Read the formula back as a sentence. Does it say what the sentence says,
   no more and no less? If two readings are reasonable, use
   `ambiguous_scope`.
