# Implementation Plan: Logical Formalization of General Hebrew Sentences

**Feature**: `005-logical-formalization` | **Date**: 2026-12-10, revised 2026-12-13 | **Spec**: [spec.md](spec.md)
**Status**: Approved 2026-12-15 (revised on top of the generic store of specs 001–002)

## Summary

Everything this feature stores goes through the generic store of spec 001
and the run records of spec 002; it adds no tables. It adds a Hebrew
segmenter, two document kinds, the general predicates, the skeleton builder,
its gate checks and the export. Collect the
evaluation sentences and seal the held-out part before any rule is written.
Build the predicate catalog from the development sentences. Then build, in
this order and without any model: the deterministic skeleton builder, the
gate (with its corruption generator), and the path from stored replies to
stored claims. Only then call the model to fill atoms on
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
    segment_he.py      # Hebrew sentence splitting rules
    segmenters.py      # the segmenter for each language, which ingestion selects
  registry/
    kinds.json         # + `wikipedia`, `constructed` (spec 001's file)
    catalog.json       # + the general predicates (spec 001's file)
  formal/
    hebrew.py          # normalisation, tokens, prefix letters
    cues.py            # cue-word lexicon, versioned
    skeleton.py        # the grammar: sentence -> skeleton or flag
    gate.py            # the checks of this feature, on top of spec 001's
    prompt.py          # the instructions for filling atoms, versioned
    reply.py           # the model's reply shape; reply -> claim of spec 001
    run.py             # one pass over a stored text, with counts
    export.py          # readable form and SMT-LIB
  evaluate/
    formal.py          # equivalence with confirmed formulas; the report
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

1. **Hebrew texts are documents of spec 001.** Wikipedia extracts are of
   kind `wikipedia` (attributes: article title, page id, snapshot;
   publication date is the snapshot's dump date); evaluation sentences written by
   hand are of kind `constructed` (attributes: author, purpose). Both kinds
   accept language `he` and format `text`. Ingestion, deduplication,
   immutability and segment storage are spec 001's; this feature adds only the
   Hebrew segmenter it selects.

2. **Hebrew sentence splitting.** A sentence ends at `.`, `!` or `?` followed
   by whitespace. It does not end inside a number (`3.5`), inside
   quotation marks or brackets, or after letters separated by full stops
   (`מ.ק.`, `ת.ז.`) or a single letter standing alone. Gershayim and geresh are accepted in both their Hebrew
   and ASCII forms; a gershayim between letters (`צה"ל`) and a geresh after a
   letter (`ג'ירפה`, `מס'`) are never quotation marks. Hebrew has no capital
   letters, so a mark just before a closing quotation mark cannot tell whether
   the outer sentence ended too; such a mark never ends a sentence, and
   neither does a mark inside a quotation that never closes. When in doubt,
   do not split, as in spec 001. Blocks and the heading rule are spec 001's. The rules
   are checked like stage 1 of `verification.md`: boundaries in the
   Wikipedia paragraphs against labels confirmed by the owner, threshold
   98%. A Hebrew abbreviation is marked with geresh or
   gershayim (`וכו'`, `מ'`, `ד"ר`) and takes no full stop, so a full stop after
   one ends the sentence like any other (amended 16.12.2026: a fixed list of
   abbreviations after which a full stop did not end the sentence was removed,
   after the owner's boundary labels showed `…וכו'. מחייבי…` as two sentences).

3. **Normalisation before matching.** Niqqud and cantillation are removed,
   the ASCII `"` and `'` are mapped to `״` and `׳`, and final letters are kept
   as written. Offsets always refer to the stored text, never to the
   normalised one.

4. **Prefix letters.** A token may start with up to three of `ו`, `ה`, `ש`,
   `ב`, `כ`, `ל`, `מ` in the orders Hebrew allows (`ו`, `ש`, `וש`, `וכש`,
   `שב`, `ומה`, …): an optional `ו`, then optionally `ש` or `כש`, then
   optionally one of `ב`, `כ`, `ל`, `מ`, then optionally the article `ה`,
   which is written only at the start or after `ו`, `ש` or `מ`. The stem left
   has at least two letters. A token is a run of letters and digits; a
   geresh or gershayim inside or at the end of a word, and a `.` or `,`
   between digits, belong to it; maqaf and hyphen separate tokens. A word is matched against the lexicon and the catalog both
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
   found through trigger forms. The run records the lexicon, grammar and
   catalog versions (the run's catalog version is spec 002's field; the
   lexicon and grammar versions go in its rules-version field). A skeleton is
   recomputed from the sentence and these versions, never stored.

7. **Tense from the catalog.** Each trigger form in the catalog carries its
   tense (past, present, future, or none for a noun or adjective). The atom's
   tense is that of its trigger, so tense needs no model and no extra rule.

8. **General predicates** are entries of spec 001's catalog in domain
   `general`, in its format: id, glosses, places (role, type `text` or
   `entity`, required), and trigger forms with their tenses. Only a place the
   predicate cannot be stated without is required. The first set is written
   from the development sentences only, 60–100 predicates, as the next catalog
   version. Place structures are written from scratch: the licence of the
   Lojban root list could not be confirmed (task T011, `research.md` R1).

9. **The model's task.** One call per sentence that has a skeleton. The
   request holds the instructions and the catalog as a cached prefix, then the
   sentence, its atom spans, and the two preceding sentences marked as
   context. The reply holds, per atom span: predicate id, trigger quote,
   arguments (place, quote) or referents (place, statement), and flags. It
   cannot express connectives.

10. **Gate order**, first contradiction rejects, missing evidence flags:
    skeleton kept (one atom per span, nothing added) → the claim checks of
    spec 001 (catalog, places, types, spans) → trigger (in the span, one of the predicate's
    forms) → arguments (each quote in the span, no overlap with the trigger
    or another argument) → cue coverage (every negation and condition cue in
    the sentence used by the skeleton or flagged) → lexicon flags (hedge,
    modal, reported speech, quantifier).

11. **Storage.** A filled skeleton becomes a claim of spec 001: its tree is
    the skeleton with atom indexes at the leaves and cue spans on the
    connectives; atoms, arguments, flags and assumptions are spec 001's
    records. Runs and outcomes are spec 002's records with producer `formal`;
    a sentence flagged by the skeleton builder has an outcome (`flagged`,
    check `skeleton`) and no claim. This feature adds no tables.

12. **Equality and equivalence for evaluation.** Atoms are compared by
    predicate and, place by place, by the normalised argument text (or the
    referent statement, or *unspecified*). Equal atoms get the same Boolean
    variable; Z3 then checks `¬(F ↔ G)` for unsatisfiability. Skeletons are
    compared the same way with atom spans as variables (SC-008).

13. **Wikipedia sentences are drawn by a fixed rule** before any rule is
    written, from a fixed snapshot of Hebrew Wikipedia (changed 2026-12-15 by
    the owner's decision: the live site refused this environment's requests,
    and a pinned snapshot is reproducible by anyone without the site):
    - *Source*: the Hugging Face dataset `wikimedia/wikipedia`, dataset commit
      `b04c8d1c…`, configuration `20231101.he` (the dump of 2023-11-01), its
      first file `train-00000-of-00004.parquet` (83,469 articles), checked by
      SHA-256. The snapshot has no revision ids; an article is identified by
      its page id and the snapshot.
    - *Articles*: in order of the SHA-256 of the title, skipping titles that
      start with «רשימת» (lists) or contain «פירושונים» (disambiguation).
    - *Paragraphs*: the lead, that is the paragraphs (separated by a blank
      line) before the first paragraph that holds a single line break (a
      section title, a list or a table) or is a heading by spec 001's rule
      (short, with no final punctuation; in this snapshot a section title
      often stands as a paragraph of its own). The article's text is stored
      unchanged with its hash.
    - *Sentences*: cut by the Hebrew segmenter of decision 2; only segments of
      kind `sentence` of 4 to 40 words count, and only those with no trace of
      text the snapshot dropped (formulas, some templates): no two spaces in a
      row, no space before `, . ; : )` or after `(`, and no end in `:` or `..`.
      (Found in a first draw, in 7 of 200 sentences; added before any label.)
    - *Cue word* (for drawing only, fixed now; the cue lexicon of task T013 is
      written later and separately): a word, stripped of punctuation and of a
      leading `ו`, `ש`, `וש` or `כש`, equal to one of לא, אין, אינו, אינה,
      אינם, אינן, בלי, אם, אז, או, אבל, אך, אולם, ואילו, בתנאי, אלא, למרות,
      וגם.
    - *Draw*: walk articles in order and their sentences in order; take a
      sentence when its class (with or without a cue word) has no more taken
      sentences than the other class (with a cue first on a tie), at most six
      per article, until 200 are taken.
    - *Split* (task T007): the contributing articles, in order; every third
      one (the 3rd, 6th, …) goes to held-out with all its sentences, so
      held-out sentences come from articles that contribute nothing to the
      development set.
    The rule, the source and the hashes are recorded in
    `eval/formal/sources/manifest.json`.

14. **Constructed sentences** are written from the edge-case list of the
    spec, about 100, before the grammar exists, and split between development
    and held-out by a fixed rule (every third to held-out).

15. **Labels.** A model may draft skeletons and formulas for the development
    set to save the owner's time; each counts only when the owner confirms or
    corrects it. Held-out labels are drafted the same way but confirmed before
    the held-out run, without the system's output being shown.

## Data model (summary)

- **Skeleton** (in memory): `{"op": "implies", "cue": [s, e], "args": [..]}`,
  leaves `{"span": [s, e]}`; or `{"flag": "unparsed_structure"}`.
- **Claim**: spec 001's, with the skeleton as tree (leaves become
  `{"atom": i}`) and one atom per atom span.
- **Reply** (per atom span): predicate id, trigger quote, arguments by place
  (quote, or referent statement for an assumed argument), and flags.

## Command line (summary)

- `axiomate ingest FILE --kind wikipedia --language he --format text --published-on … --attr article_title=… --attr page_id=… --attr snapshot=…` (spec 001)
- `axiomate formal skeleton TEXT_ID` – skeletons only; no model.
- `axiomate formal run TEXT_ID [--allow-calls] [--max-calls N]`
- `axiomate formal show CLAIM_ID [--smtlib]`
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
| Lojban root list licence unclear | Checked (T011): not confirmed, so place structures are written from scratch |
| Wikipedia text changes | Revisions are pinned and extracts stored unchanged with hashes |
| Shared records do not fit general sentences | Found while building phases 4–6; any change goes into specs 001–002 themselves, not around them |

## Phases

1. Hebrew texts: the two document kinds and the Hebrew segmenter (needs
   spec 001's phase 7).
2. Evaluation sentences: guide, constructed sentences, Wikipedia collection,
   split; held-out sealed.
3. Catalog version 1 and the cue lexicon, from development data only.
4. Skeleton builder, measured on development (no model).
5. The gate, with the corruption generator (no model).
6. Formalization from stored replies into spec 001's claims; export (no model).
7. Live calls for atoms on development. *Needs the API key.*
8. Evaluation; held-out run once.
9. Polish.

Detailed tasks are in [tasks.md](tasks.md).
