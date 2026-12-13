# Tasks: Logical Formalization of General Hebrew Sentences

**Inputs**: [spec.md](spec.md), [plan.md](plan.md)

`[P]` marks tasks that can run in parallel. Tests are written first and must
fail before the implementation is written (constitution principle VIII).
Decision numbers refer to the plan.

## Delegation

A task marked `[delegate: sonnet]` or `[delegate: haiku]` may be handed by the
primary session to a sub-agent running that model. A task is marked only
when all of these hold:

- the task line, the plan decisions it cites and the files it names are
  everything needed to do it; nothing from the conversation is required;
- its result is checked mechanically – by tests that already exist, or by a
  command whose output is a number or a pass/fail;
- a mistake in it would show, not stay silent;
- it is large enough that the sub-agent's start-up reading is small beside
  the work itself.

Unmarked tasks are done by the primary session: they need judgment, write the
tests or data that other tasks are judged by, or are irreversible (the
held-out run). Tasks marked **owner** need the repository owner. The primary
session reviews every delegated result before ticking the task.

## Phase 1 – Document store redesign and Hebrew texts (FR-001, FR-002)

- [ ] T001 Write the amendment to spec 001: one `document` table for every kind of text, filing-only provenance in a `filing` table, segmenter chosen by language (decision 1).
- [ ] T002 [P] Tests for the redesigned schema: `document`, `filing` and `segment` with immutability triggers; a filing without a `filing` row is refused; a Hebrew text needs no `filing` row.
- [ ] T003 [P] Tests for Hebrew ingestion: provenance required (source, reference, retrieval date), same bytes stored once, same bytes with other provenance refused, text returned unchanged.
- [ ] T004 [P] Tests for Hebrew sentence splitting (decision 2): numbers, abbreviations with geresh and gershayim in both forms, quotations, «when in doubt do not split».
- [ ] T005 [delegate: sonnet] Implement the redesigned `store/schema.sql`, `documents/ingest.py` and `documents/segment_he.py`, and `axiomate ingest --language he`, until the tests of T002–T004 pass and every existing test of specs 001–002 passes unchanged against the new schema (decision 1).

**Checkpoint**: filings and Hebrew texts share one store; specs 001–002 still pass.

## Phase 2 – Evaluation sentences (sealed before any rule)

- [ ] T006 Write `eval/formal/guide.md`: how to write a skeleton, an atom, an assumption and each flag, with one worked example per connective and per flag.
- [ ] T007 Write about 100 constructed sentences from the spec's edge-case list; split them by the fixed rule (decision 14).
- [ ] T008 [delegate: sonnet] Write `tools/collect_wikipedia.py` implementing the rule of decision 13 exactly, with a test on a stored sample response; run it to draw about 200 sentences; store extracts unchanged with manifest, revisions and hashes.
- [ ] T009 [delegate: haiku] Write `eval/formal/splits.json` from the outputs of T007 and T008, and a test that no sentence or article is on both sides and that no test file outside `tests/eval/` opens a held-out file.
- [ ] T010 **owner** Label sentence boundaries in the Wikipedia paragraphs (drafted by script, confirmed by the owner); measure the splitting rules: ≥ 98%.

**Checkpoint**: the held-out set is sealed. Its text is not read again until phase 8.

## Phase 3 – Catalog and cue lexicon (development data only)

- [ ] T011 **owner** Draft skeletons and formulas for the development sentences (the primary session drafts); the owner confirms or corrects each. Store in `eval/formal/gold/`.
- [ ] T012 [P] [delegate: sonnet] Tests for the catalog loader (decision 8): unique ids, places numbered from 1, every trigger form tagged with a tense, no form shared by two predicates without a recorded reason.
- [ ] T013 [P] Tests for `formal/hebrew.py` (decisions 3–4): niqqud removal, quote mapping, prefix stripping in allowed orders, the `ו` exception list, offsets kept on the stored text.
- [ ] T014 Check the licence of the Lojban root list; record the result in `research.md`. If it does not allow reuse, place structures are written from scratch.
- [ ] T015 Write catalog version 1 (60–100 predicates) from the confirmed development formulas.
- [ ] T016 Write cue lexicon version 1 (`formal/cues.py`), including the ambiguity patterns.
- [ ] T017 [delegate: sonnet] Implement `formal/hebrew.py` and `formal/catalog.py` until the tests of T012–T013 pass and catalog version 1 loads.

**Checkpoint**: catalog and lexicon exist, built only from development data.

## Phase 4 – Skeleton builder (Story 0, no model)

- [ ] T018 [P] Tests for the five acceptance scenarios of Story 0.
- [ ] T019 [P] Tests for each grammar rule of decision 5: every cue form, condition before and after its consequent, «רק אם», «אלא אם», «אם ורק אם», double negation, coordination inside an argument, a comma between clauses.
- [ ] T020 [delegate: haiku] Write a test that `formal/skeleton.py` imports nothing from `axiomate.interpret` or `anthropic`, and a test that two runs over the development sentences give identical skeletons.
- [ ] T021 Implement `formal/skeleton.py` and `axiomate formal skeleton`.
- [ ] T022 Measure on the development set: skeleton precision (target ≥ 98%) and coverage (target ≥ 60%). Widen the grammar on development data only, raising its version on every change. Update `status.html`.

**Checkpoint**: skeletons are measured on development; still no model call.

## Phase 5 – Formulas and the gate (Story 1, no model)

- [ ] T023 [P] [delegate: sonnet] Tests for the formula model of the plan's data model section and for status derivation, which follows the rule of spec 001 (any unresolved flag: `not-formalizable`; else any assumption: `formal-with-assumptions`; else `formal`).
- [ ] T024 [delegate: sonnet] Write `tools/corrupt_formulas.py`: from each confirmed development formula, at least 10 per kind – negation dropped, negation added, connective changed, places swapped, predicate changed, argument not in sentence, argument outside its span, flag removed – each with its expected check from the gate order of decision 10. Deterministic: same input, same output.
- [ ] T025 Tests for the six acceptance scenarios of Story 1 and for both sets (confirmed and corrupted).
- [ ] T026 Implement `formal/formula.py` and `formal/gate.py` (decision 10).
- [ ] T027 Measure: corrupted caught 100% (SC-004); confirmed development formulas pass ≥ 98% (SC-005). Update `status.html`.

**Checkpoint**: the gate is verified without any model call.

## Phase 6 – Formalization from stored replies (Story 2, Story 3; no model)

- [ ] T028 [delegate: sonnet] Add the formula tables of decision 11 to `store/schema.sql`, append-only with triggers, with tests that every table refuses update and delete.
- [ ] T029 [P] Tests for the reply shape and for turning a reply into atoms: quote found, not found, outside the span, referent as assumption.
- [ ] T030 [P] Tests for the run from hand-written replies: acceptance scenarios 1–5 of Story 2, counts add up, a second run changes nothing.
- [ ] T031 [P] [delegate: sonnet] Tests for export: the readable form, and SMT-LIB 2 accepted by Z3 for every confirmed development formula (SC-006).
- [ ] T032 [delegate: sonnet] Implement `formal/reply.py`, `formal/run.py`, `formal/export.py`, `axiomate formal run` (without calls) and `axiomate formal show`, until the tests of T029–T031 pass. Follow the shape of `interpret/run.py` of spec 002.

**Checkpoint**: the whole path works from stored replies.

## Phase 7 – Live calls for atoms (needs the API key)

- [ ] T033 Write the instructions (`formal/prompt.py`), version 1.
- [ ] T034 [delegate: sonnet] Connect `formal/run.py` to `interpret/client.py` of spec 002, with `--allow-calls`, the call limit and the reply key of FR-011; test against the stand-in client used by spec 002's tests.
- [ ] T035 Run the first 20 development sentences; compare cost with the estimate; stop if more than twice.
- [ ] T036 Run the rest of the development set; tune the instructions on development only, raising the instruction version on every change.
- [ ] T037 [delegate: haiku] Commit the development replies under `eval/formal/replies/`; add a test that the development run reproduces from them with no call.

**Checkpoint**: development numbers exist; instructions, catalog, lexicon and grammar are frozen.

## Phase 8 – Evaluation (Story 4)

- [ ] T038 [P] Tests for the equivalence check (decision 12) on hand-built cases: same formula, reordered, different connective, different argument, flagged.
- [ ] T039 [delegate: sonnet] Implement `evaluate/formal.py` and `axiomate formal evaluate` until the tests of T038 pass; the report states each number, its data and its threshold (SC-001 to SC-010).
- [ ] T040 [delegate: haiku] Run `axiomate formal evaluate --split development`; commit the report under `eval/formal/reports/`.
- [ ] T041 **owner** Confirm the held-out labels, without seeing system output.
- [ ] T042 Held-out run, once, with everything frozen; commit its replies and its report.
- [ ] T043 Compare every result with its threshold; update `status.html` with the held-out numbers and what they do not cover.

**Checkpoint**: all success criteria are measured.

## Phase 9 – Polish

- [ ] T044 [delegate: haiku] Run the full pipeline twice from a fresh store; confirm the second run makes no call and the two exports are identical (SC-007); report the result.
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
