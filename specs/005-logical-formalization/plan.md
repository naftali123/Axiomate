# Implementation Plan: Logical Formalization of General Hebrew Sentences

**Feature**: `005-logical-formalization` | **Date**: 2026-12-10 | **Spec**: [spec.md](spec.md)
**Status**: Draft – awaiting approval

> **Pending revision.** The revised spec 001 (2026-12-13) now owns storage and
> the predicate catalog. Decision 1, decision 8 (catalog location) and
> decision 11 (tables) will be rewritten on top of it after spec 002 is
> revised; until then the revised spec 001 prevails where they differ.

## Summary

Redesign the document store so filings and general Hebrew texts share one document table. Collect the
evaluation sentences and seal the held-out part before any rule is written.
Build the predicate catalog from the development sentences. Then build, in
this order and without any model: the deterministic skeleton builder, the
formula model and the gate (with its corruption generator), and the path from
stored replies to stored formulas. Only then call the model to fill atoms on
the development set. Last, export to a solver and run the evaluation, with the
held-out set run once.

Everything up to the live calls can be built and measured without an API key.

## Technical context

| Item | Choice |
|---|---|
| Language, storage, testing | As in specs 001–002: Python 3.12, SQLite, pytest, test-first |
| Hebrew handling | Project-owned rules, standard library only: no morphological analyser, no parser |
| Catalog | A versioned JSON file in the repository, loaded and validated by a Pydantic model |
| Model (atoms only) | As in spec 002: Claude Opus 5.5 through the Anthropic SDK, structured output validated by Pydantic |
| Solver | Z3 (`z3-solver`) as a new optional extra `logic`; used for export checks and evaluation, never by the gate |
| Export format | SMT-LIB 2 |
| Wikipedia access | The public MediaWiki API of he.wikipedia.org, read once by a collection script; the product never reads it |

## Constitution check

| Principle | How this plan complies |
|---|---|
| I. Model proposes, code decides | The skeleton builder has no model dependency (enforced by a test that `formal/skeleton.py` imports nothing from `interpret/`). The model fills atoms only; `formal/gate.py` decides. |
| II. Traceability | The model returns quotes, not offsets. Code finds each trigger and argument inside its atom span; anything not found verbatim is rejected. Cue spans come from the rules. |
| III. No silent assumptions | An argument not in the sentence (an implicit subject, a pronoun's referent) is stored as an assumption with origin `model`. |
| IV. Flag rather than guess | `unparsed_structure`, `ambiguous_scope`, `quantified`, `unknown_predicate`, hedges: flagged, never resolved by the gate or the rules. |
| V. Reproducibility | Skeletons are a pure function of sentence, lexicon, grammar and catalog versions. Replies are stored under request hash, model, instruction version and catalog version. |
| VI. Time-indexed claims | Tense comes from the catalog's tagged trigger form (decision 7); the document date is when it was said. |
| VIII. Verified, test-first | Each phase starts with its tests. The held-out sentences are sealed in phase 2, before the catalog or the grammar exist. |
| IX. Status page | Updated at each checkpoint. |

No violations.

## Project structure

```
src/axiomate/
  documents/
    ingest.py          # one ingestion path; filing provenance only for filings
    segment_he.py      # Hebrew sentence splitting rules
  formal/
    hebrew.py          # normalisation, tokens, prefix letters
    catalog.py         # load and validate the predicate catalog
    catalog/predicates.json
    cues.py            # cue-word lexicon, versioned
    skeleton.py        # the grammar: sentence -> skeleton or flag
    formula.py         # skeleton, atom and formula models; equality
    gate.py            # checks a filled skeleton; one outcome per sentence
    prompt.py          # the instructions for filling atoms, versioned
    reply.py           # the model's reply shape
    run.py             # one pass over a stored text, with counts
    export.py          # readable form and SMT-LIB
  evaluate/
    formal.py          # equivalence with confirmed formulas; the report
  store/schema.sql     # redesigned: document, filing, and the formula tables
eval/formal/
  sources/             # Wikipedia extracts, unchanged, with manifest
  sentences.jsonl      # every evaluation sentence, with its origin
  gold/                # confirmed skeletons and formulas
  guide.md             # the labelling guide
  splits.json          # development and held-out
  replies/             # stored model replies
  reports/
tools/
  collect_wikipedia.py # draws sentences by the fixed rule
  corrupt_formulas.py  # deterministic generator of gate test cases
```

## Design decisions

1. **One document table for every kind of text.** No stored data needs to
   be kept, so the schema is redesigned rather than extended. `document`
   holds what every text has: id (SHA-256 of the bytes), language (`en` or
   `he`), format, source name, source reference (for Wikipedia: article title
   and revision id), retrieval date, publication date when known, the
   original, the canonical text and the rule versions. What only a filing
   has – publisher CIK, document type, fiscal year and period – moves to a
   `filing` table with one row per filing document. Claims about companies
   read the publisher from `filing`; formulas need no publisher. `segment` is
   shared; the segmenter is chosen by language. The spec 001 amendment
   (T001) records this split. Existing development stores are discarded and
   rebuilt from the repository's data; no migration is written.

2. **Hebrew sentence splitting.** A sentence ends at `.`, `!` or `?` followed
   by whitespace. It does not end inside a number (`3.5`), after an
   abbreviation from a fixed list (`וכו'`, `מס'`, `עמ'`, `ד"ר`, …), or inside
   quotation marks. Gershayim and geresh are accepted in both their Hebrew
   and ASCII forms. When in doubt, do not split, as in spec 001. The rules
   are checked like stage 1 of `verification.md`: boundaries in the
   Wikipedia paragraphs against labels confirmed by the owner, threshold
   98%.

3. **Normalisation before matching.** Niqqud and cantillation are removed,
   the ASCII `"` and `'` are mapped to `״` and `׳`, and final letters are kept
   as written. Offsets always refer to the stored text, never to the
   normalised one.

4. **Prefix letters.** A token may start with up to three of `ו`, `ה`, `ש`,
   `ב`, `כ`, `ל`, `מ` in the orders Hebrew allows (`ו`, `ש`, `וש`, `וכש`,
   `שב`, `ומה`, …). A word is matched against the lexicon and the catalog both
   as written and with each allowed prefix removed. A leading `ו` counts as a
   conjunction unless the token is on a fixed list of words that begin with
   `ו` (`ועדה`, `ורד`, `ויכוח`, …). The list is part of the lexicon and
   versioned with it.

5. **The grammar** is a small recursive descent over cue tokens, in order of
   binding, weakest first:
   - `iff`: «אם ורק אם»;
   - `implies`: «אם X (אז) Y», «Y אם X», «Y בתנאי ש X», «Y רק אם X»
     (Y → X), «Y אלא אם X» (¬X → Y);
   - `or`: «או»;
   - `and`: «ו», «וגם», «אבל», «אך», «אולם», «ואילו»;
   - `not`: «לא», «אין», «אינו/אינה/…», «בלי», «לא נכון ש».

   A conjunction or disjunction splits clauses only when both sides hold a
   trigger form from the catalog; otherwise it is coordination inside an
   argument («ג'ון ומרי הלכו») and the sentence is flagged
   `coordinated_argument` in this version. A negation directly before a
   trigger negates that atom; «לא נכון ש» negates the clause after it. A
   negation followed by a conjunction whose second side has no subject of its
   own («הוא לא בא ודיבר») is on the ambiguity list and flagged. A comma that
   joins two clauses with no cue word, or any cue the grammar cannot place,
   gives `unparsed_structure`.

6. **The skeleton depends on the catalog**, because clause boundaries are
   found through trigger forms. A skeleton records the lexicon, grammar and
   catalog versions. This extends FR-025, which names the lexicon and grammar
   versions; the catalog version is added for the same reason.

7. **Tense from the catalog.** Each trigger form in the catalog carries its
   tense (past, present, future, or none for a noun or adjective). The atom's
   tense is that of its trigger, so tense needs no model and no extra rule.

8. **Catalog format.** One entry per predicate: `id`, Hebrew gloss, places
   (`n`, Hebrew role, English role), trigger forms (each with its tense), and
   an optional Lojban root it was adapted from. Version 1 is written from the
   development sentences only, 60–100 predicates. The Lojban root list is used
   only after its licence is confirmed (task T014); otherwise place
   structures are written from scratch.

9. **The model's task.** One call per sentence that has a skeleton. The
   request holds the instructions and the catalog as a cached prefix, then the
   sentence, its atom spans, and the two preceding sentences marked as
   context. The reply holds, per atom span: predicate id, trigger quote,
   arguments (place, quote) or referents (place, statement), and flags. It
   cannot express connectives.

10. **Gate order**, first contradiction rejects, missing evidence flags:
    skeleton kept (one atom per span, nothing added) → catalog (predicate
    exists, places exist) → trigger (in the span, one of the predicate's
    forms) → arguments (each quote in the span, no overlap with the trigger
    or another argument) → cue coverage (every negation and condition cue in
    the sentence used by the skeleton or flagged) → lexicon flags (hedge,
    modal, reported speech, quantifier).

11. **Storage**, append-only with triggers like every other table, in the
    redesigned schema (decision 1): `skeleton` (sentence, versions,
    tree as canonical JSON, or a flag), `formula` (skeleton, run, status),
    `formula_atom` (formula, path in the tree, predicate, trigger span,
    tense), `formula_argument` (atom, place, span or assumption),
    `formula_flag`, `formalization_run`, `formalization_outcome`. The
    schema files are rewritten, not stacked as numbered migrations; the
    version number restarts once the redesign lands.

12. **Equality and equivalence for evaluation.** Atoms are compared by
    predicate and, place by place, by the normalised argument text (or the
    referent statement, or *unspecified*). Equal atoms get the same Boolean
    variable; Z3 then checks `¬(F ↔ G)` for unsatisfiability. Skeletons are
    compared the same way with atom spans as variables (SC-008).

13. **Wikipedia sentences are drawn by a fixed rule** before any rule is
    written: the articles listed on the Hebrew Wikipedia featured-articles
    page at a recorded revision, in listed order; from each, the first
    paragraphs of the article body at a recorded revision; every sentence
    with at least one cue word, plus an equal number without, alternately,
    until the quota is met. The rule, the revisions and the hashes are
    recorded in `eval/formal/sources/manifest.json`. Held-out sentences come
    from articles that contribute nothing to the development set.

14. **Constructed sentences** are written from the edge-case list of the
    spec, about 100, before the grammar exists, and split between development
    and held-out by a fixed rule (every third to held-out).

15. **Labels.** A model may draft skeletons and formulas for the development
    set to save the owner's time; each counts only when the owner confirms or
    corrects it. Held-out labels are drafted the same way but confirmed before
    the held-out run, without the system's output being shown.

## Data model (summary)

- **Skeleton**: `{"op": "implies", "cue": [s, e], "args": [..]}`, leaves
  `{"atom": [s, e]}`; or `{"flag": "unparsed_structure"}`.
- **Atom**: predicate id, trigger span, tense, and for each place one of
  `{"span": [s, e]}`, `{"assumption": "..."}` or `"unspecified"`.
- **Formula**: a skeleton whose leaves are atoms, plus flags and assumptions;
  status `formal`, `formal-with-assumptions` or `not-formalizable`, derived as
  for claims.

## Command line (summary)

- `axiomate ingest FILE --language he --source … --ref … --retrieved-on …` (filing provenance only for filings)
- `axiomate formal skeleton TEXT_ID` – skeletons only; no model.
- `axiomate formal run TEXT_ID [--allow-calls] [--max-calls N]`
- `axiomate formal show FORMULA_ID [--smtlib]`
- `axiomate formal evaluate --split development|held-out`

Errors and outputs follow the conventions of specs 001–002.

## Cost

- About 300 sentences, about two thirds expected to get a skeleton: about 200
  calls for the development and held-out sets together, plus re-runs of the
  development set while tuning (say three): about 600 calls.
- Per call about 4,000 input tokens (mostly the cached instructions and
  catalog) and 300 output tokens: roughly $5–10 in total at list price.
- The same stop rule as spec 002: stop if the first 20 calls cost more than
  twice their estimate.

## Risks

| Risk | Mitigation |
|---|---|
| Skeleton coverage below 60% because Hebrew is freer than the grammar | Measured on development first; widen the grammar or lower the threshold (spec Q4), never let the model build structure |
| The `ו` rule splits a word that begins with ו | Exception list in the versioned lexicon; skeleton precision (98%) catches it on held-out |
| Catalog tuned to the development set | Held-out sentences sealed before the catalog; out-of-catalog sentences count as correct flags but lower coverage, reported as such |
| Labelling 300 formulas takes the owner's time | Drafts by a model, confirmation by the owner; the guide fixes one way to write each case |
| Lojban root list licence unclear | Checked before use (T014); fallback is to write place structures from scratch |
| Wikipedia text changes | Revisions are pinned and extracts stored unchanged with hashes |
| The redesign breaks the financial pipeline of specs 001–002 | Its tests run unchanged against the new schema before anything of this feature is added (T005) |

## Phases

1. Document store redesign and Hebrew texts: spec 001 amendment, schema, ingestion, sentence splitting.
2. Evaluation sentences: guide, constructed sentences, Wikipedia collection,
   split; held-out sealed.
3. Catalog version 1 and the cue lexicon, from development data only.
4. Skeleton builder, measured on development (no model).
5. Formulas and the gate, with the corruption generator (no model).
6. Formalization from stored replies; storage and export (no model).
7. Live calls for atoms on development. *Needs the API key.*
8. Evaluation; held-out run once.
9. Polish.

Detailed tasks are in [tasks.md](tasks.md).
