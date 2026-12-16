# Implementation Plan: Document Store and Claim Foundation

**Feature**: `001-claim-foundation` | **Date**: 2026-11-12, revised 2026-12-13 | **Spec**: [spec.md](spec.md)
**Status**: Approved 2026-11-12 · Implemented 2026-11-13 · Revision approved 2026-12-13

## Summary

Two foundations every later stage relies on: an immutable, content-addressed
document store with addressable sentences, and a claim store that accepts only
well-typed claims whose spans match the stored text. The revision makes both
generic: documents carry a kind and attributes checked against a registry, and
claims are formulas over predicates from a catalog, with typed arguments.
Everything in this feature is deterministic; no language model is involved.

## Technical context

| Item | Choice |
|---|---|
| Language | Python 3.12 |
| Schema and validation | Pydantic 2; one model per value type, registries validated on load |
| Storage | SQLite, through the standard library; JSON columns checked with `json_valid` |
| Registries | Versioned JSON files inside the package |
| HTML text extraction | Standard-library HTML parser with project-owned rules |
| Sentence segmentation | Project-owned rule-based segmenters, one per language |
| Numbers | Decimal, never floating point |
| Interface | Python library plus a command-line tool with JSON input and output |
| Testing | pytest, written test-first |
| Runtime dependencies | Pydantic only |

Reasons for each choice are in [research.md](research.md).

## Constitution check

| Principle | How this plan complies |
|---|---|
| I. Model proposes, code decides | No model in this feature. `claims.submit` is the single entry point for every producer of claims (specs 002 and 005), so nothing can bypass validation. |
| II. Traceability | A claim stores document id, offsets and the quote; every other span (cue, trigger, value) must match the stored text inside the same segment. |
| III. No silent assumptions | An assumed argument needs an assumption record naming its atom and place, with a mandatory origin. Status is derived, not chosen. |
| IV. Flag rather than guess | An unspecified required place needs an unresolved flag; the claim is then `not-formalizable`. |
| V. Reproducibility | Identity is a content hash; no wall-clock time; rule, registry and catalog versions are recorded. |
| VI. Time-indexed claims | `said_on` is mandatory; the period a fact is about is a typed place of its predicate. |
| VIII. Verified, test-first | The revision is built against the Verification section; every measurement of the first version is reproduced on the new structure before the revision counts as done. |
| IX. Status page | Updated at each checkpoint. |

No violations.

## Project structure

```
src/axiomate/
  registry/
    kinds.json       # document kinds and their attributes
    catalog.json     # predicates and their places
    registry.py      # load, validate and version both files
  documents/
    ingest.py        # kind and attribute checks, hashing, deduplication
    html_text.py     # deterministic visible-text extraction
    segment.py       # segmenter selection by language; English rules
  claims/
    values.py        # the five value types
    formula.py       # tree, atoms, arguments; canonical form
    status.py        # derives the formalization status
    submit.py        # catalog, type and span checks, versioning
    query.py         # lookup by predicate and arguments; source tracing
  store/
    schema.sql       # the fixed set of tables and immutability triggers
    db.py            # connection, transactions, canonical export
  cli.py
tools/
  corrupt_claims.py  # deterministic generator of malformed claims
  claims_to_atoms.py # rewrites the first version's claims as atoms, once
```

## Design decisions

1. **Document identity is the SHA-256 of the original bytes.** Ingesting the
   same bytes with the same provenance returns the existing record; with any
   provenance different, it is rejected as a conflict.
2. **Kind and attributes.** `document` has columns only for what every text
   has. What one kind needs is in `attributes` (JSON), checked against the
   kind registry on ingestion: required attributes present, no unknown
   attribute, every value of its type. Attributes are written once and read
   whole, so a JSON column is used rather than an attribute-value table. A
   frequently searched attribute gets an index on its JSON path.
3. **Canonical text.** Plain text is normalized (Unicode NFC, `\n` line
   endings). HTML is reduced to visible text by fixed rules: hidden blocks are
   skipped and embedded structured-data tags are removed while the figures
   they wrap are kept. In HTML, non-breaking spaces become ordinary spaces,
   whitespace inside a block collapses to one space, and the non-empty cells
   of a table row are joined by a tab. A row made of a list marker and one
   cell of text is stored as ordinary text.
4. **Segments.** The segmenter is chosen by language and its version stored
   on the document. English rules: block elements end a segment; each table
   row is one segment; a plain-text line is a table row between `<TABLE>`
   markers or when it looks like columns; after an abbreviation, initials or
   a heading number the segmenter does not split; a short unsplit block with
   no closing punctuation is a heading.
5. **Addresses.** A sentence is addressed by document id and index. A span is
   a document id plus start and end offsets in the canonical text.
6. **Span grounding.** The quote must equal the canonical text between its
   offsets and lie inside one segment. Every other span of the claim – cues,
   triggers, values – must lie inside that segment and is read from the
   stored text, never taken from the submission.
7. **The catalog.** A predicate has numbered places, each with a role, a value
   type, whether it is required, and the type's constraints. The catalog is
   versioned and each claim records the version it was checked against.
   Removing or renumbering a place requires a new catalog version; claims
   already stored keep theirs.
8. **Value types are a closed set**: `entity`, `amount`, `period`, `enum`,
   `text`. Each is a Pydantic model; the value column holds its canonical
   JSON. The financial rules of the first version live in the types:
   `amount` checks low ≤ high, equality unless a range, currency against unit;
   `period` checks start ≤ end.
9. **Every place has exactly one argument row**, in one of four states:
   `given`, `assumed` (an assumption must name the atom and place),
   `unspecified` (a required place needs a covering unresolved flag), `absent`
   (only for a place that is not required). This replaces the field groups of
   the first version: what was a group of fields is now one place.
10. **Formula tree** in canonical JSON on the claim; atoms and arguments in
    their own tables so they can be searched. The tree refers to atoms by
    index. Canonical form: keys sorted, no whitespace, decimals in plain form.
11. **Immutability in the database.** Triggers reject every update and delete
    on every table.
12. **Claim identity and versioning.** The id hashes document, span and the
    sorted predicate set. A correction inserts the next version; earlier
    versions stay readable.
13. **Derived status.** Any unresolved flag gives `not-formalizable`; otherwise
    any assumption gives `formal-with-assumptions`; otherwise `formal`.
14. **Companies** are entities with the scheme `cik`, keys zero-padded to ten
    digits.
15. **Search** by predicate joins atom and argument and filters on JSON paths
    of the values (`2.fiscal_year`). Results are ordered by the period end of
    the first period place when there is one, then publication date, document
    id, segment index, claim id, version.
16. **Determinism test.** The store has a canonical export; two independent
    runs over the same inputs must produce identical exports.
17. **No migration.** The schema is rewritten. Stores built with the first
    version are discarded and rebuilt from the repository's data.

## Knowledge kept from building the first version

- **Year-to-date periods.** Quarterly reports state six-month and nine-month
  figures as often as quarterly ones: fiscal periods include `H1` and `9M`.
- **Negative values.** A loss or a decrease is a negative amount.
- **Fixtures carry the quote, not offsets.** Offsets depend on the stored
  text; each fixture names its filing and quote, and the test locates the
  quote after ingestion.
- **Absent versus unspecified.** A place missing from a submission is a
  malformed claim; a place given as `unspecified` is an admission that the
  text does not say, and needs a flag.
- **Duplicates and corrections.** An identical resubmission stores nothing
  new; a different claim for the same id needs `--supersedes`.
- **Order of checks** is fixed so that the same faulty claim always gets the
  same code.
- **Value arithmetic is not checked here.** That the stated value times its
  scale equals the base value is a check for the validation gate.
- **Pinned output.** The hash of each sample filing's canonical text is
  recorded, so a change in extraction output cannot pass unnoticed.

## Risks

| Risk | Mitigation |
|---|---|
| Guarantees move from database constraints to code | One write path (`claims.submit`, `documents.ingest`); a test that no other module writes to the tables; the database still checks JSON validity, states and immutability |
| Queries across atoms and JSON values are slower | Indexes on predicate and on the JSON paths that are searched; the data is small |
| The rewrite of the 21 claims changes their meaning | `claims_to_atoms.py` is checked field by field against the originals |
| Segmenter mis-splits text | Version stored per document; boundary measurement repeated |
| Catalog changes break stored claims | Each claim records its catalog version; places are never renumbered within a version |

## Phases

The first version was built in phases 1–6 (see [tasks.md](tasks.md)). The
revision is phase 7:

1. Registries: kind registry, catalog with the four financial predicates.
2. Value types and the formula model.
3. Schema and ingestion with kinds and attributes.
4. Claim submission, query and tracing on the new structure.
5. Fixtures rewritten; every measurement repeated.
