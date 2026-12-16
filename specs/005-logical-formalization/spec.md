# Feature Specification: Logical Formalization of General Hebrew Sentences

**Feature**: `005-logical-formalization`
**Created**: 2026-12-09
**Status**: Approved 2026-12-10 · Revised 2026-12-13 to build on the generic
store of spec 001 (storage, catalog format and formula structure now come from
there). The revision was approved on 2026-12-15.
**Domain**: General Hebrew text (a second domain, beside corporate financial disclosures)
**Builds on**: [001-claim-foundation](../001-claim-foundation/spec.md),
[002-interpretation-gate](../002-interpretation-gate/spec.md)

## Purpose

Specs 001 and 002 store claims as formulas over catalog predicates, but
produce only the simplest kind from text: one atom of a financial predicate.
Without this feature they turn a sentence into one atomic financial claim: a metric, a
value and a period. They cannot express how statements combine ("if … then",
"and", "or", "not"), and they read only sentences that hold a figure.

This feature turns a general Hebrew sentence into a **formula in predicate
logic**:

- **Atoms** are predicates with numbered places, taken from a fixed,
  versioned predicate catalog. A predicate's places have fixed roles, in the
  manner of Lojban root words: `travel(x1 traveller, x2 destination,
  x3 origin, x4 route, x5 means)`.
- **Arguments** fill places. Each filled argument is an exact span of the
  sentence. An optional place the sentence does not fill is *absent*; a
  required place the sentence does not fill is *unspecified* and flagged.
  Neither is ever guessed.
- **Connectives** join atoms: negation, and, or, if-then, if-and-only-if.

Example: «אם יורד גשם והכביש חלק, אז ניסע לאט» becomes

```
( rain(x1=absent) ∧ slippery(x1="הכביש") ) → travel_slowly(x1=we, x2=absent)
   trigger «יורד גשם»      trigger «חלק»               trigger «ניסע לאט»
   cues: «אם» → implies, «ו» → and
```

`rain(x1 place)`, `slippery(x1 surface)` and `travel_slowly(x1 traveller,
x2 destination)` are catalog predicates. The subject of «ניסע» ("we") is not
a word in the sentence, so it is recorded as an assumption, not as a quoted
argument.

The output is meant to be judged and compared later (stages 6 and 7). This
feature produces and checks formulas; it does not compare them.

The work is split in two (decided 2026-12-09, see Clarifications):

- **The logical skeleton** – negation, connectives and conditions, and the
  spans that become atoms – is built by **deterministic rules** from a fixed
  lexicon of cue words and a small grammar. No model takes part. A sentence
  the rules cannot break down is flagged, never guessed.
- **The atoms** – which catalog predicate each atom span expresses and which
  words fill which places – are **proposed by a language model** and checked
  by the deterministic gate.

For the example, the rules produce `(A ∧ B) → C` with A = «יורד גשם»,
B = «הכביש חלק», C = «ניסע לאט»; the model then fills A, B and C.

The reason for the split: a mistake in the skeleton (a lost negation, a
reversed condition) inverts what a sentence says and would lead the solver to
the opposite verdict, so this part must not depend on a model. Choosing a
predicate and its places needs an understanding of the words that rules
cannot yet give in Hebrew, and every such choice can be checked against the
sentence and the catalog.

It covers pipeline stages 1 (ingestion, extended to Hebrew), 2
(interpretation) and 3 (validation gate) for this domain. The constitution
applies unchanged: a language model proposes, deterministic code decides
(principle I).

## User Scenarios

### Story 0 – Break a sentence into its logical skeleton (Priority: P1)

A Hebrew sentence goes through fixed rules that find its negations,
connectives and conditions and cut it into atom spans. The result is the same
on every run and involves no model.

**Why this priority**: the skeleton decides what a sentence asserts. It is
fully deterministic and can be built and measured before any model is called.

**Independent test**: run the rules on the development sentences and compare
each skeleton with the confirmed one.

**Acceptance scenarios**:

1. **Given** «אם יורד גשם והכביש חלק, אז ניסע לאט», **when** it is broken
   down, **then** the skeleton is `(A ∧ B) → C` with the three atom spans and
   the cue spans «אם», «ו», «אז».
2. **Given** a condition after its consequent («ניסע לאט אם יירד גשם»),
   **when** it is broken down, **then** the condition is still the antecedent.
3. **Given** a negation cue, **when** it is broken down, **then** the skeleton
   holds a negation whose scope follows the grammar's rule, or the sentence is
   flagged `ambiguous_scope` when the grammar lists the pattern as ambiguous.
4. **Given** a sentence the grammar cannot break down, **when** it is broken
   down, **then** it is flagged `unparsed_structure` and no model is asked to
   build its structure.
5. **Given** a sentence with no connective and no negation, **when** it is
   broken down, **then** the skeleton is a single atom span.

### Story 1 – Check a proposed formula against its sentence (Priority: P1)

A candidate formula arrives for a sentence. Before it is stored, fixed rules
check that every predicate, argument and connective in it rests on words that
are actually in the sentence, and that no negation or condition in the
sentence was dropped.

**Why this priority**: as in spec 002, this is the safeguard that makes a
model usable at all. It is deterministic and can be built and verified before
any model is called.

**Independent test**: submit correct formulas and copies with one element
changed (a dropped negation, a swapped place, a changed connective, a wrong
predicate, an argument not in the sentence) and confirm that every changed
copy is caught and every correct formula passes.

**Acceptance scenarios**:

1. **Given** a formula whose predicates, arguments and connectives are all
   backed by the sentence, **when** it is checked, **then** it passes.
2. **Given** a formula with an argument that is not a verbatim span of the
   sentence, **when** it is checked, **then** it is rejected, naming the atom
   and place.
3. **Given** a sentence with a negation word («לא», «אין», «אינו», …) and a
   formula with no matching negation, **when** it is checked, **then** it is
   rejected.
4. **Given** a candidate that does not keep the skeleton exactly (an atom
   added or merged, a connective changed, such as an «או» read as "and"),
   **when** it is checked, **then** it is rejected.
5. **Given** a sentence with a hedge or modal word («אולי», «כנראה», «צריך»,
   «לדבריו»), **when** a formula without a matching flag is checked, **then**
   it is flagged.
6. **Given** a predicate that is not in the catalog, or a place number the
   predicate does not have, **when** it is checked, **then** it is rejected.

### Story 2 – Formalize sentences from a stored Hebrew text (Priority: P2)

A user stores a Hebrew text and asks for its sentences to be formalized. Each
sentence gets a formula, a flag with a reason code, or both. Running the same
request again gives the same result without calling the model.

**Why this priority**: this is the capability the feature exists for.

**Independent test**: formalize one stored text twice and confirm that each
sentence has an outcome, each stored formula traces to its sentence, and the
second run makes no model call and changes nothing.

**Acceptance scenarios**:

1. **Given** a stored Hebrew text, **when** formalization runs, **then** every
   sentence gets exactly one recorded outcome: a passed formula, a flagged
   formula, or a rejection.
2. **Given** a sentence that needs a predicate outside the catalog, **when** it
   is formalized, **then** it is flagged `unknown_predicate`, not mapped to the
   nearest predicate.
3. **Given** a sentence whose negation or connective scope can be read two ways,
   **when** it is formalized, **then** it is flagged `ambiguous_scope`, not
   resolved silently.
4. **Given** an argument that is a pronoun or an implicit subject, **when** it
   is formalized, **then** the referent is recorded as an assumption with its
   origin, or the place is flagged `unresolved_reference`.
5. **Given** a text already formalized with the same model, instructions and
   catalog version, **when** formalization runs again, **then** stored replies
   are reused, no call is made and the store does not change.

### Story 3 – Read the result as logic (Priority: P3)

A user reads a stored formula in a readable form and can hand it to a standard
logic solver.

**Independent test**: export the formulas of the evaluation set in solver
input form and confirm that a solver loads every one without error.

**Acceptance scenarios**:

1. **Given** a stored formula, **when** it is shown, **then** it reads as a
   formula with each atom's predicate, its places and the quoted words.
2. **Given** a stored formula, **when** it is exported, **then** the export is
   accepted by a standard solver as well-formed input.

### Story 4 – Report how well it works (Priority: P3)

A maintainer runs an evaluation and gets precision, coverage and flag
correctness, on development sentences and separately on held-out sentences.

### Edge cases

- A condition without «אז»: «אם יירד גשם ניסע לאט».
- A condition after the consequent: «ניסע לאט אם יירד גשם».
- «אלא אם», «רק אם», «בתנאי ש».
- A prefixed conjunction or negation: «והכביש», «שלא».
- «אבל», «אך», «למרות ש» (and, with a contrast the logic does not keep).
- «או» meant as exclusive or.
- Double negation: «לא נכון שהוא לא בא».
- Negation with an unclear scope: «הוא לא בא ודיבר».
- An implicit subject in the verb: «ניסע», «הלכתי».
- A pronoun pointing to an earlier sentence: «הוא».
- Reported speech: «השר אמר שהמחירים יירדו».
- Quantifiers: «כל», «אף», «חלק מ», «רוב».
- Habitual or generic statements: «כשיורד גשם הכביש חלק».
- A question, a command or a wish (not a statement).
- Presupposition: «הוא הפסיק לעשן».
- A sentence with no predicate in the catalog at all.

## Requirements

### Functional requirements – input

- **FR-001**: Hebrew texts MUST be stored as documents of spec 001. This
  feature adds two document kinds to the kind registry: `wikipedia` (article
  title, page id, snapshot; publication date is the snapshot's dump date)
  and `constructed` (author and purpose; for sentences written for the
  evaluation set), both in language `he`.
- **FR-002**: This feature MUST provide the Hebrew segmenter that spec 001
  selects by language: fixed rules, recorded with a rules version.

### Functional requirements – representation

- **FR-003**: Claims, atoms, arguments, flags and assumptions MUST be those of
  spec 001: a claim is a formula over atoms of catalog predicates. This
  feature adds no tables.
- **FR-004**: This feature MUST add the **general predicates** to the catalog
  of spec 001 (domain `general`): each with a Hebrew gloss, numbered places,
  and its Hebrew trigger forms, each form tagged with its tense. Places are of
  type `text` or `entity` (a quoted span). Only a place the predicate cannot
  be stated without is required; an unfilled optional place is *absent*,
  meaning the sentence does not say.
- **FR-005**: An argument that is not a word of the sentence (an implicit
  subject, a pronoun's referent) MUST be `assumed`, with an assumption of
  origin `model`, as spec 001 requires.
- **FR-006**: Every atom MUST carry its trigger span; every connective MUST
  carry the span of its cue word (FR-027).
- **FR-007**: An atom's tense MUST be the tense of its trigger form in the
  catalog (principle VI). The document's publication date is when it was said.
- **FR-008**: Explicit quantifiers («כל», «אף», «רוב», …) are out of the first
  version: a sentence that uses one is flagged `quantified`.
- **FR-028**: This feature adds the flag reasons `unparsed_structure`,
  `ambiguous_scope`, `quantified`, `unknown_predicate`,
  `coordinated_argument` and `not_a_statement` (a question, command or wish)
  to spec 001's list.

### Functional requirements – logical skeleton (deterministic)

- **FR-024**: The skeleton MUST be built by fixed rules: a versioned lexicon
  of cue words for negation («לא», «אין», «אינו», «בלי», …), conjunction
  («ו», «וגם», «אבל», «אך», …), disjunction («או»), condition («אם … (אז)»,
  «בתנאי ש», «רק אם», «אלא אם») and biconditional («אם ורק אם»), including
  their forms with prefix letters; and a small versioned grammar that orders
  them and cuts the sentence into atom spans.
- **FR-025**: The skeleton builder MUST be deterministic and MUST NOT call a
  model. The versions of its lexicon and grammar MUST be recorded on every run
  (the `run` record of spec 002); a skeleton is recomputed from the sentence
  and these versions, not stored.
- **FR-026**: A sentence the grammar cannot break down MUST be flagged
  `unparsed_structure`; a sentence that matches a pattern the grammar lists as
  ambiguous MUST be flagged `ambiguous_scope`. In both cases no structure is
  proposed by any other means, no claim is stored, and the run records the
  sentence's outcome as `flagged` with the check `skeleton`.
- **FR-027**: Every connective in the skeleton MUST carry the span of its cue
  word; a connective with no cue word is not produced.

### Functional requirements – interpretation (atoms)

- **FR-009**: For each atom span of a skeleton, a language model MAY propose
  the predicate and the place for each argument. The model receives the
  sentence, the atom spans, the context needed to read them and the predicate
  catalog, and only that; no information about the user or the project. The
  model never proposes or changes the skeleton.
- **FR-010**: The system, not the model, MUST locate every quoted span in the
  stored text and compute its offsets. A quote not found verbatim in the
  sentence is rejected.
- **FR-011**: The model's reply MUST be stored unchanged under a key made of
  the request's hash, the model version, the instruction version and the
  catalog version. A run with the same key MUST reuse it and make no call.
- **FR-012**: Stored replies for the evaluation sentences MUST be kept in the
  repository, so tests and evaluation run without the model.
- **FR-013**: A failed or unreadable reply MUST store nothing, MUST be
  reported, and MUST NOT stop the rest of the text.

### Functional requirements – validation gate

- **FR-014**: Every candidate formula MUST pass the gate before it is stored.
  The gate MUST be deterministic and MUST NOT call a model.
- **FR-015**: Beyond the checks of the claim store of spec 001 (catalog,
  places, types, spans), the gate MUST reject an atom when: a quoted argument or
  trigger is not in the sentence; the trigger or an argument lies outside the
  atom's span; the trigger is not one of the catalog's words for that
  predicate.
- **FR-016**: The gate MUST reject a candidate that does not keep the
  skeleton exactly: one atom per atom span, no connective added, removed or
  changed. As a safeguard on the rules themselves, every negation cue and
  every conditional cue in the sentence must be used by the skeleton or
  covered by a flag.
- **FR-017**: The gate MUST flag a formula when the sentence holds a hedge,
  modal, reported-speech or quantifier word from a fixed lexicon and the
  formula carries no matching flag; and when it matches a fixed list of
  scope-ambiguity patterns (for example a negation followed by «ו» or «או»).
- **FR-018**: The gate MUST give each candidate exactly one outcome –
  `passed`, `flagged` (stored as not formalizable, with reason codes) or
  `rejected` (not stored) – and record the outcome, the check that decided it
  and the atom, place or connective concerned.
- **FR-019**: When evidence is missing the gate MUST flag, never fill the gap
  itself (principle IV).

### Functional requirements – output

- **FR-020**: Formulas MUST be stored through the claim store of spec 001, and
  runs and outcomes in the records of spec 002 with producer `formal`.
- **FR-021**: The system MUST render a formula in a readable form and export
  it in a standard solver input format.

### Functional requirements – evaluation

- **FR-022**: Development and held-out sentences MUST be listed in a split
  file; held-out sentences MUST NOT be used to write the catalog, the
  instructions or the gate's lexicons.
- **FR-023**: The evaluation report MUST state each number, the data it was
  measured on and its threshold.

### Key entities

- **General predicate**: a catalog entry of spec 001 in domain `general`, with
  Hebrew trigger forms tagged by tense.
- **Skeleton**: the connective tree of a sentence with an atom span at each
  leaf and a cue span on each connective; built by rules only, recomputed
  from the sentence and the rule versions.
- **Formula**: a claim of spec 001 whose tree is the skeleton and whose atoms
  fill its spans.
- **Gate outcome**, **model reply record** and **run**: as in spec 002.

## Out of scope

- Comparing formulas, entailment, contradiction or any verdict (stages 6–7).
- Coreference across sentences; entity identity across documents.
- Quantifiers, modal and temporal operators (flagged, not formalized).
- Questions, commands and wishes (flagged, not formalized).
- Languages other than Hebrew for this domain.
- Rules that fill atoms. They may be added later for simple patterns as the
  catalog grows; in this feature atoms come from the model only.
- Any change to the financial pipeline of specs 001–002.

## Success criteria

Thresholds approved 2026-12-10 (Q4).

- **SC-001 (precision)**: on the held-out sentences, at least 95% of the passed
  formulas are logically equivalent to the confirmed formula.
- **SC-002 (coverage)**: on the held-out sentences that have a confirmed
  formula, at least 50% get a passed formula that is equivalent to it.
- **SC-003 (no false pass)**: on held-out sentences whose confirmed label is a
  flag (hedged, ambiguous, quantified, out of catalog), at least 95% do not
  pass.
- **SC-004**: every deliberately corrupted formula is caught by the gate with
  the expected reason code.
- **SC-005**: at least 98% of the confirmed formulas of the development set
  pass the gate.
- **SC-006**: every exported formula is accepted by the solver as well-formed.
- **SC-007**: a second run makes no model call and leaves the store unchanged.
- **SC-008 (skeleton precision)**: on the held-out sentences, at least 98% of
  the skeletons the rules produce (not flagged) are equivalent to the
  confirmed skeleton.
- **SC-009 (skeleton coverage)**: on the held-out sentences that have a
  confirmed formula, the rules produce a skeleton for at least 60%.
- **SC-010 (atom precision)**: on the held-out sentences, at least 95% of the
  atoms that pass the gate are the same as the confirmed atom for that span.

Precision is set above coverage on purpose (principle IV).

## Verification

This feature covers stages 1–3 for general Hebrew text. The project-wide
strategy is in [../verification.md](../verification.md).

**Definitions**

- Two atoms are *the same* when they have the same predicate and, place by
  place, the same argument: the same quoted span, the same recorded referent,
  or both *absent* (or both *unspecified*).
- Two formulas are *equivalent* when, with same atoms mapped to the same
  propositional variable, a solver proves each implies the other. Equivalence
  is checked by the solver, not by comparing text, so `q ∧ p` equals `p ∧ q`.
- *Precision*, *coverage* and *no false pass* are as in SC-001 to SC-003.

| What is verified | Method | Data | Threshold |
|---|---|---|---|
| The gate catches wrong formulas (SC-004) | Submit corrupted copies of confirmed formulas | A deterministic generator, at least 10 per kind: negation dropped, negation added, connective changed, places swapped, predicate changed, argument not in sentence, flag removed | 100%, each with the expected code |
| The gate lets correct formulas through (SC-005) | Submit confirmed formulas | Development set | ≥ 98% pass |
| Formulas are right (SC-001) | Solver equivalence with the confirmed formula | Held-out set | ≥ 95% |
| Enough is formalized (SC-002) | Solver equivalence with the confirmed formula | Held-out set | ≥ 50% |
| Flags are not bypassed (SC-003) | Outcome on sentences labelled as flag | Held-out set | ≥ 95% not passed |
| The skeleton is right (SC-008) | Solver equivalence with the confirmed skeleton, atom spans as variables | Held-out set | ≥ 98% |
| The rules break down enough (SC-009) | Share of sentences with a confirmed formula that get a skeleton | Held-out set | ≥ 60% |
| Atoms are right (SC-010) | Compare each passed atom with the confirmed atom for its span | Held-out set | ≥ 95% |
| The skeleton is deterministic | Run the rules twice | All sentences | Identical skeletons |
| Output is well-formed (SC-006) | Load every export into the solver | All stored formulas | 100% |
| Runs are reproducible (SC-007) | Run twice; count calls; compare exports | Development set with stored replies | No call on the second run; exports identical |
| Nothing is silently dropped | Count outcomes | Any run | Passed + flagged + rejected = proposed |

**Data collection**

- **Sentences**: about 300, split into a development set (about 200) and a
  held-out set (about 100), chosen by a fixed rule before formalization is
  built. About a third are constructed sentences that cover every connective,
  cue word and edge case listed above; the rest are real sentences from an
  Hebrew Wikipedia (Q1), with provenance recorded as for the
  filings.
- **Confirmed formulas**: every label takes judgment, so each is confirmed by
  a person (verification.md, "Confirmed labels"). A label may be drafted by a
  model or a script but counts only once a person confirms it. A sentence's
  label is either a formula or a flag with its reason code.
- **Labelling guide**: written before labelling starts, with the catalog and
  one worked example per connective and per flag.

**What these numbers will not show**

- Equivalence is judged against one confirmed reading. A sentence with two
  reasonable readings should be labelled as a flag; if a person missed the
  second reading, the numbers do not show it.
- About 100 held-out sentences give a rough estimate: one error moves
  precision by about one point.
- Coverage depends on the catalog's size: a sentence outside the catalog is a
  correct flag, but lowers coverage.
- Whether formulas from different sentences can be compared (the purpose of
  the catalog) is not measured here; it belongs to stages 6 and 7.

## Dependencies and assumptions

- **Specs 001 and 002 (revised 2026-12-13)**: the store, the catalog format,
  the formula structure, the claim rules, and the run and outcome records.
- **Model service**: as in spec 002 (Claude through Anthropic's API), for
  atoms only.
- **Solver**: a standard SMT or SAT solver, used for export checks and for the
  equivalence measure. Chosen in the plan.
- **Hebrew morphology**: the gate matches words through the inflected forms
  listed in the catalog and a fixed list of prefix letters («ו», «ה», «ש», «ב»,
  «כ», «ל», «מ»), with no external morphological tool. The plan may revise
  this if the forms prove too many to list.

## Clarifications

Resolved on 2026-12-13 (revision):

- **Built on the generic store.** Storage, the catalog format, the formula
  structure and the claim rules are those of the revised spec 001; runs and
  outcomes those of the revised spec 002. This feature adds the Hebrew
  segmenter, two document kinds, the general predicates, the skeleton builder,
  its gate checks and the export. Skeletons are recomputed, not stored.
- **Unfilled places.** An optional place the sentence does not fill is
  *absent*; only a required one is *unspecified*, which flags the claim.

Resolved on 2026-12-10:

- **Q1 – Source of real sentences.** Hebrew Wikipedia (CC BY-SA), with
  provenance recorded for every sentence (article, revision, retrieval date,
  hash). Changed on 2026-12-15: the sentences come from a fixed, published
  snapshot of Hebrew Wikipedia (the dump of 2023-11-01), and provenance is the
  snapshot, the article's page id and the hash of its text (plan decision 13). About a third of the set stays constructed sentences that cover every
  connective, cue word and edge case.
- **Q3 – First catalog.** About 60–100 predicates, chosen from the
  development sentences only, with place structures adapted from the Lojban
  root list where one fits. Whether the Lojban list's licence allows this is
  checked in the plan; if it does not, place structures are written afresh.
- **Q4 – Thresholds.** As in Success criteria: 95% precision, 50% coverage,
  95% no false pass; 100% and 98% for the gate; 98% skeleton precision, 60%
  skeleton coverage, 95% atom precision. If skeleton coverage falls short,
  the answer is to widen the grammar or lower the threshold, never to let a
  model build the structure.

Resolved on 2026-12-09:

- **Q2 – Who proposes formulas.** Deterministic rules build the logical
  skeleton; a language model only fills its atoms. Alternatives considered: a
  model proposing whole formulas (rejected: an error in a connective or a
  negation inverts the meaning, and the structure would then rest on a model);
  rules only (rejected for now: no reliable Hebrew parser for choosing
  predicates and places). Consequences: sentences the rules cannot break down
  are flagged `unparsed_structure`, which lowers coverage; the skeleton,
  catalog and gate can be built and measured without a model.

## Constitution check

- I (model proposes, code decides): FR-009, FR-014, FR-025; Q2 – the
  logical structure involves no model at all.
- II (traceability): FR-005, FR-006, FR-010, FR-020.
- III (no silent assumptions): FR-005, FR-006 (implicit referents and cues are
  assumptions).
- IV (flag rather than guess): FR-008, FR-016, FR-017, FR-019; SC-003.
- V (reproducibility): FR-011, FR-012, SC-007.
- VI (time-indexed claims): FR-007.
- VII (inconsistency is not falsehood): no verdicts in this feature.
- VIII (verified, test-first): the Verification section fixes method, data
  and thresholds; the held-out set is chosen before the stage is built.
- IX (status page): updated with this draft.
