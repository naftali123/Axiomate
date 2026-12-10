# Tasks: Logical Formalization of General Hebrew Sentences

**Inputs**: [spec.md](spec.md), [plan.md](plan.md)

`[P]` marks tasks that can run in parallel. Tests are written first and must
fail before the implementation is written (constitution principle VIII).
Decision numbers refer to the plan.

## Phase 1 – Hebrew texts (FR-001, FR-002)

- [ ] T001 Write the amendment to spec 001: a second kind of document, Hebrew text with general provenance, in tables of its own (decision 1).
- [ ] T002 [P] Tests for schema version 3, part 1: `text_document` and `text_segment`, with immutability triggers; a version-2 store is upgraded in place.
- [ ] T003 [P] Tests for Hebrew ingestion: provenance required, same bytes stored once, same bytes with other provenance refused, text returned unchanged.
- [ ] T004 [P] Tests for Hebrew sentence splitting: numbers, abbreviations with geresh and gershayim (both forms), quotations, «when in doubt do not split».
- [ ] T005 Implement `store/schema_v3.sql` (part 1), `documents/hebrew_ingest.py`, `documents/segment_he.py` and `axiomate text ingest`.

**Checkpoint**: Hebrew texts are stored and split; boundaries are measured in phase 2.

## Phase 2 – Evaluation sentences (sealed before any rule)

- [ ] T006 Write `eval/formal/guide.md`: how to write a skeleton, an atom, an assumption and each flag, with one worked example per connective and per flag.
- [ ] T007 Write about 100 constructed sentences from the spec's edge-case list; split them by the fixed rule (decision 14).
- [ ] T008 Write `tools/collect_wikipedia.py` and draw about 200 sentences by the fixed rule (decision 13); store extracts unchanged with manifest, revisions and hashes.
- [ ] T009 Write `eval/formal/splits.json` and a test that no sentence or article is on both sides and that no test of phases 3–7 reads held-out files.
- [ ] T010 Label sentence boundaries in the Wikipedia paragraphs (draft by script, confirmed by the owner); measure the splitting rules: ≥ 98%.

**Checkpoint**: the held-out set is sealed. Its text is not read again until phase 8.

## Phase 3 – Catalog and cue lexicon (development data only)

- [ ] T011 Draft skeletons and formulas for the development sentences (a model may draft); the owner confirms or corrects each. Store in `eval/formal/gold/`.
- [ ] T012 [P] Tests for the catalog loader: unique ids, places numbered from 1, every trigger form tagged with a tense, no form shared by two predicates without a recorded reason.
- [ ] T013 [P] Tests for `formal/hebrew.py`: niqqud removal, quote mapping, prefix stripping in allowed orders, the `ו` exception list, offsets kept on the stored text.
- [ ] T014 Check the licence of the Lojban root list; record the result in `research.md`. If it does not allow reuse, place structures are written from scratch.
- [ ] T015 Write catalog version 1 (60–100 predicates) from the confirmed development formulas.
- [ ] T016 Write cue lexicon version 1 (`formal/cues.py`), including the ambiguity patterns.
- [ ] T017 Implement `formal/hebrew.py` and `formal/catalog.py`.

**Checkpoint**: catalog and lexicon exist, built only from development data.

## Phase 4 – Skeleton builder (Story 0, no model)

- [ ] T018 [P] Tests for the five acceptance scenarios of Story 0.
- [ ] T019 [P] Tests for each grammar rule of decision 5: every cue form, condition before and after its consequent, «רק אם», «אלא אם», «אם ורק אם», double negation, coordination inside an argument, a comma between clauses.
- [ ] T020 Test that `formal/skeleton.py` imports nothing that can call a model, and that two runs give identical skeletons.
- [ ] T021 Implement `formal/skeleton.py` and `axiomate formal skeleton`.
- [ ] T022 Measure on the development set: skeleton precision (target ≥ 98%) and coverage (target ≥ 60%). Widen the grammar on development data only, raising its version on every change. Update `status.html`.

**Checkpoint**: skeletons are measured on development; still no model call.

## Phase 5 – Formulas and the gate (Story 1, no model)

- [ ] T023 [P] Tests for the formula model and status derivation.
- [ ] T024 Write `tools/corrupt_formulas.py`: at least 10 per kind – negation dropped, negation added, connective changed, places swapped, predicate changed, argument not in sentence, argument outside its span, flag removed – each with its expected check.
- [ ] T025 Tests for the six acceptance scenarios of Story 1 and for both sets (confirmed and corrupted).
- [ ] T026 Implement `formal/formula.py` and `formal/gate.py` (decision 10).
- [ ] T027 Measure: corrupted caught 100% (SC-004); confirmed development formulas pass ≥ 98% (SC-005). Update `status.html`.

**Checkpoint**: the gate is verified without any model call.

## Phase 6 – Formalization from stored replies (Story 2, Story 3; no model)

- [ ] T028 Schema version 3, part 2: skeleton, formula, atom, argument, flag, run and outcome tables, with immutability triggers and tests.
- [ ] T029 [P] Tests for the reply shape and for turning a reply into atoms: quote found, not found, outside the span, referent as assumption.
- [ ] T030 [P] Tests for the run from hand-written replies: acceptance scenarios 1–5 of Story 2, counts add up, a second run changes nothing.
- [ ] T031 [P] Tests for export: the readable form, and SMT-LIB loaded by Z3 for every confirmed formula (SC-006).
- [ ] T032 Implement `formal/reply.py`, `formal/run.py`, `formal/export.py`, `axiomate formal run` (without calls) and `axiomate formal show`.

**Checkpoint**: the whole path works from stored replies.

## Phase 7 – Live calls for atoms (needs the API key)

- [ ] T033 Write the instructions (`formal/prompt.py`), version 1.
- [ ] T034 Connect `formal/run.py` to the client of spec 002 with `--allow-calls` and the call limit.
- [ ] T035 Run the first 20 development sentences; compare cost with the estimate; stop if more than twice.
- [ ] T036 Run the rest of the development set; tune the instructions on development only, raising the instruction version on every change.
- [ ] T037 Commit the development replies; test that the development run reproduces from them with no call.

**Checkpoint**: development numbers exist; instructions, catalog, lexicon and grammar are frozen.

## Phase 8 – Evaluation (Story 4)

- [ ] T038 [P] Tests for the equivalence check (decision 12) on hand-built cases: same formula, reordered, different connective, different argument, flagged.
- [ ] T039 Implement `evaluate/formal.py` and `axiomate formal evaluate`.
- [ ] T040 Development report.
- [ ] T041 The owner confirms the held-out labels, without seeing system output.
- [ ] T042 Held-out run, once, with everything frozen; commit its replies and its report.
- [ ] T043 Compare every result with its threshold (SC-001 to SC-010); update `status.html` with the held-out numbers and what they do not cover.

**Checkpoint**: all success criteria are measured.

## Phase 9 – Polish

- [ ] T044 Reproducibility: a second full run makes no call and leaves the export identical (SC-007).
- [ ] T045 Quickstart for this feature; run it end to end.
- [ ] T046 Update `README.md` (second domain), `specs/verification.md` and `status.html`.

## Dependencies

- Phase 2 needs phase 1. Phases 3–6 need phase 2 sealed.
- Phase 4 needs phase 3. Phase 5 needs phase 4. Phase 6 needs phase 5.
- Phase 7 needs phase 6 and the API key. Phase 8 needs phase 7.
- If a threshold is missed, the result is reported as it is. Any later change
  to the catalog, lexicon, grammar or instructions raises its version, and the
  held-out set counts as used: a new held-out set is needed for the next claim
  of success.
