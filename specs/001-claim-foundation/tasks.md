# Tasks: Disclosure Ingestion and Claim Foundation

**Inputs**: [spec.md](spec.md), [plan.md](plan.md), [data-model.md](data-model.md),
[contracts/cli.md](contracts/cli.md)

Phases 1–6 built the first version (2026-11-13) and stay as its record. Phase
7 rebuilds the store on the revised design.

`[P]` marks tasks that can run in parallel. `[S1]`–`[S3]` tie a task to a user
story. Within each story, tests are written first and must fail before the
implementation is written (constitution principle VIII).

## Phase 1 – Setup

- [x] T001 Create `pyproject.toml`, the `src/axiomate` package and the pytest configuration.
- [x] T002 Choose five US-listed companies from the `kapilrao/SEC-EDGAR` dataset and list them with their identifiers and the ten filings to use in `tests/fixtures/documents/SOURCES.md`.
- [x] T003 Extract the ten filings (quarterly and annual reports; at least three plain text and at least five HTML with embedded figures) and store them unchanged, each with accession number, dataset file, retrieval date and SHA-256 hash.
- [x] T004 [P] Write `tools/read_embedded_figures.py` and use it to extract the embedded structured figures for the four metrics from the HTML filings into `tests/fixtures/facts/`.
- [x] T005 [P] Confirm sentence boundaries for at least 200 segments across the filings; save under `tests/fixtures/boundaries/`. *Done: 241 labels. An independent splitter agrees with 236; the other 5 (lists numbered inside a sentence) were decided by the repository owner in favour of the labels. Four labels had been corrected earlier while building the segmenter (see the README there).*
- [x] T006 [P] Write at least 20 well-formed claims by hand from the filings under `tests/fixtures/claims/good/`, each checked against the structured figures where available. *Done: 21 claims; 7 checked against embedded figures, 14 by reading the text.*
- [x] T007 Write `tools/corrupt_claims.py`, a deterministic generator that produces at least five malformed claims per rejection code from the good claims, into `tests/fixtures/claims/bad/`.

**Checkpoint**: the verification data in the spec's Verification section exists and is recorded with its provenance.

## Phase 2 – Foundation (blocks all stories)

- [x] T008 Write tests that updates and deletes are refused on every table.
- [x] T009 Write `store/schema.sql` with the tables from the data model and the immutability triggers.
- [x] T010 Write `store/db.py`: connection, transactions and the canonical export.
- [x] T011 Write the error type carrying code, field and message, shared by library and command line.

**Checkpoint**: an empty store can be created and exported.

## Phase 3 – Story 1: Ingest a disclosure (P1)

- [x] T012 [P] [S1] Tests for text normalization and HTML visible-text extraction: golden files, and every structured figure present in the stored text.
- [x] T013 [P] [S1] Tests for segmentation: abbreviations, decimals, headings, table rows, non-overlap, and at least 98% agreement with the confirmed boundary labels.
- [x] T014 [P] [S1] Integration tests for the five acceptance scenarios of Story 1, plus provenance conflict.
- [x] T015 [S1] Implement `documents/html_text.py`.
- [x] T016 [S1] Implement `documents/segment.py`.
- [x] T017 [S1] Implement `documents/ingest.py`: provenance checks, hashing, deduplication, storage.
- [x] T018 [S1] Implement `axiomate ingest` and `axiomate document show`.

**Checkpoint**: Story 1 passes its independent test; quickstart steps 1–2 work. *Reached. Measured on the ten filings: round trip 10/10, no duplicates 10/10, tagged figures 100%, sentence boundaries 241/241 against labels confirmed by independent cross-check.*

## Phase 4 – Story 2: Record a grounded claim (P2)

- [x] T019 [P] [S2] Unit tests for the claim, flag and assumption models, including decimal handling and FR-017.
- [x] T020 [P] [S2] Unit tests for status derivation.
- [x] T021 [P] [S2] Integration tests for the five acceptance scenarios of Story 2 and every rejection code.
- [x] T022 [S2] Implement `claims/schema.py`.
- [x] T023 [S2] Implement `claims/status.py`.
- [x] T024 [S2] Implement `claims/submit.py`: schema check, span grounding, segment containment, versioning.
- [x] T025 [S2] Implement `axiomate claim add`.
- [x] T026 [S2] Measure the rejection rate on the malformed fixture set; it must be 100% (SC-004).

**Checkpoint**: Story 2 passes its independent test; quickstart step 3 works. *Reached. Measured: 21 of 21 good claims accepted with the expected status; 40 of 40 corrupted claims rejected with the expected code and field, five per code.*

## Phase 5 – Story 3: Find and trace (P3)

- [x] T027 [P] [S3] Integration tests for the three acceptance scenarios of Story 3, including stable ordering and version handling.
- [x] T028 [S3] Implement `claims/query.py`.
- [x] T029 [S3] Implement `axiomate claim list` and `axiomate claim source`.

**Checkpoint**: Story 3 passes its independent test; quickstart step 4 works. *Reached.*

## Phase 6 – Polish

- [x] T030 Determinism test: two fresh runs over all fixtures produce identical exports (SC-005).
- [x] T031 Edge-case tests from the spec: duplicated figure, range and bound values, restated figure, non-calendar fiscal year.
- [x] T032 Run the quickstart end to end and correct any drift between it and the tool.
- [x] T033 Update `status.html`: stages 1 and 5 marked built and tested, spec table, date.
- [x] T034 Update `README.md` with installation and usage.

**Checkpoint**: all 34 tasks are done (2026-11-13). Two fresh runs give identical
exports, also when the claims are submitted in the opposite order; the
quickstart was run end to end with the installed command-line tool. The edge
case "a company changes its name or is acquired" needs no code in this
feature: a company is identified by its key, not its name; a change of key
through an acquisition is left to the context stores.

## Phase 7 – Revision: generic store (2026-12-13)

Delegation follows `CLAUDE.md`: `[delegate: …]` tasks may go to a sub-agent
on that model; the primary session reviews each result before ticking it.

- [x] T035 Write `registry/kinds.json` version 1 (`filing`) and `registry/catalog.json` version 1 (the four financial predicates and `financial_figure`, with their English trigger terms), exactly as in the data model.
- [x] T036 [P] Tests for the registries: both files load and validate; unknown keys, duplicate ids and places not numbered from 1 are refused; the version is reported.
- [x] T037 [P] Tests for the five value types: every rule in the data model's value-types table, decimals in plain form, canonical JSON.
- [x] T038 [P] Tests for the formula model: each operator's arity, atom references by index, every place with exactly one argument, the four argument states, canonical form round-trip.
- [x] T039 [delegate: sonnet] Implement `registry/registry.py`, `claims/values.py` and `claims/formula.py` until the tests of T036–T038 pass (plan decisions 7–10).
- [x] T040 [P] Tests for the rewritten schema: the fixed set of tables of the data model, `json_valid` on every JSON column, updates and deletes refused on every table.
- [x] T041 [P] Tests for ingestion by kind: each required attribute missing, an unknown attribute, each attribute of the wrong type – each rejected with its code and the attribute named; a language with no segmenter rejected; `provenance_conflict` when any provenance differs.
- [x] T042 [delegate: sonnet] Rewrite `store/schema.sql` and `documents/ingest.py`, add segmenter selection by language and the `ingest` options of the contract, until the tests of T040–T041 pass and every Story 1 test of phase 3 passes on the new structure (plan decisions 1–4, 17).
- [x] T043 Write `tools/claims_to_atoms.py`; rewrite the 21 good claims as atoms (polarity as a negation node, comparison as the baseline place) and check each field by field against its original.
- [x] T044 Write at least 10 claims with connectives from sentences of the development filings, under `tests/fixtures/claims/good/`.
- [x] T045 [delegate: sonnet] Rewrite `tools/corrupt_claims.py`: at least five corrupted claims per rejection code of `claim add` in the contract, from the good claims of T043–T044, deterministic, each with its expected code, atom and place.
- [x] T046 Tests for the seven acceptance scenarios of Story 2 and for every rejection code of `claim add`.
- [x] T047 [delegate: sonnet] Rewrite `claims/submit.py` and `claims/status.py` and `axiomate claim add` until the tests of T046 pass (data model: argument rules, identity, order of checks).
- [x] T048 Tests for Story 3 on the new structure: search by predicate and argument paths, company keys without leading zeros, stable order, latest version versus all versions.
- [x] T049 [delegate: sonnet] Rewrite `claims/query.py`, `axiomate claim list` and `axiomate claim source` until the tests of T048 pass (plan decision 15).
- [x] T050 [delegate: haiku] Write a test that no module other than `documents/ingest.py`, `claims/submit.py`, `store/db.py` and `store/runs.py` (spec 002, plan decision 14) contains an `INSERT` statement.
- [x] T051 [delegate: haiku] Determinism: two fresh runs over all fixtures give identical exports, also with the claims submitted in reverse order (SC-005).
- [x] T052 Measure against the Verification section – good claims accepted 100% with the expected status, bad claims rejected 100% with the expected code, formulas round-trip 100%, Story 1 numbers unchanged – and update `status.html`.
- [x] T053 [delegate: sonnet] Run `quickstart.md` end to end with the installed tool and correct any drift between it and the tool.

**Checkpoint**: the revision is done when every measurement of the first
version is reproduced on the new structure and the new rows of the
Verification section are met.

## Dependencies

- Phase 2 blocks phases 3–5.
- Phase 4 needs phase 3 (claims point into stored documents).
- Phase 5 needs phase 4.
- Within a phase, `[P]` tasks touch different files and can run together.
- Phase 7: T035 first; T039 needs T036–T038; T042 needs T039–T041; T043–T045
  need T039; T047 needs T042–T046; T049 needs T047–T048; T050–T053 last.

## Suggested delivery

Stop after each checkpoint for review: Story 1 alone is a usable document store,
Story 2 adds the guarded claim store, Story 3 makes it auditable.
