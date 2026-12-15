# Tasks: Claim Interpretation and Validation Gate

**Inputs**: [spec.md](spec.md), [plan.md](plan.md), [data-model.md](data-model.md),
[contracts/cli.md](contracts/cli.md)

`[P]` marks tasks that can run in parallel. Tests are written first and must
fail before the implementation is written (constitution principle VIII).

## Phase 1 – Validation gate (Story 1, no model)

- [x] T001 [P] Tests for reading figures, scale words and signs from quotes taken from the development filings.
- [x] T002 [P] Tests for reading dates and period phrases.
- [x] T003 [P] Tests for the term lists: metric terms, component terms, hedging and forward-looking words.
- [x] T004 Implement `gate/numbers.py`, `gate/periods.py`, `gate/lexicon.py`.
- [x] T005 Write `tools/claims_from_facts.py`: correct claims built mechanically from the tagged figures of the development filings.
- [x] T006 Write `tools/corrupt_for_gate.py`: at least 10 corrupted claims per kind (digit, scale, sign, period, metric, hedge removed, assumption removed), each with its expected outcome and check.
- [x] T007 Tests for the five acceptance scenarios of Story 1 and for both generated sets.
- [x] T008 Implement `gate/check.py`.
- [x] T009 Implement `axiomate claim check`.
- [x] T010 Measure: corrupted caught 100% (SC-003), correct pass ≥ 98% (SC-004). Update `status.html`.

**Checkpoint**: the gate is verified without any model call. *Reached
2026-11-13. Corrupted claims caught: 84 of 84, twelve of each kind, each by the
expected check. Correct claims passing: 115 of 115 (19 hand-written, 96 built
from tagged figures). On the first run it was 112 of 115: the gate flagged
three hand-written claims of spec 001 whose period came from "the same period
in 1995" with no assumption recorded. The claims were at fault, not the gate;
the assumptions were added.*

## Phase 2 – Held-out data

- [x] T011 Choose at least eight HTML filings with tagged figures from at least four companies not in the development set, including one annual report; record them in `eval/filings/` with manifest and hashes.
- [x] T012 Extract their tagged figures into `eval/facts/` without reading the filings' text.
- [x] T013 Write `eval/splits.json` and a test that no filing is on both sides and that held-out files are not referenced by any test of phases 1, 3 or 4.

**Checkpoint**: the held-out set exists and is sealed. *Reached 2026-11-13:
eight filings from eight companies (seven quarterly reports, one annual
report), 213 tagged figures for the four metrics. Chosen by a recorded rule
from metadata and tag counts; the text was not read.*

## Phase 3 – Interpretation from stored replies (Story 2, no model)

- [x] T014 [P] Tests for segment selection and context, on development filings.
- [x] T015 [P] Tests for the reply model and for turning a reply into candidates: quote found, quote not found, duplicate, null fields, another company.
- [x] T016 [P] Tests for the reply store: key, write once, read, missing.
- [x] T017 Schema version 2: tables for runs and candidate outcomes, with immutability triggers and tests; stores of version 1 are upgraded in place.
- [x] T018 Implement `interpret/select.py`, `interpret/reply.py`, `interpret/replies.py`.
- [x] T019 Tests for a run from hand-written replies: acceptance scenarios 1–5 of Story 2, counts add up, second run changes nothing.
- [x] T020 Implement `interpret/run.py` and `axiomate interpret` without calls.

**Checkpoint**: the whole path works from stored replies; still no model call.
*Reached 2026-11-13. T021 (the instructions, version 1) was written here as
well, because the instruction version is part of every reply key; the
instructions have not been tried on a model yet and will be tuned in phase 4.*

## Phase 3a – Revision: atoms of the generic store (2026-12-13)

Needs phase 7 of spec 001 (the generic store). Delegation follows
`CLAUDE.md`: `[delegate: …]` tasks may go to a sub-agent on that model; the
primary session reviews each result before ticking it.

- [x] T035 Move the predicate terms of `gate/lexicon.py` into the English trigger terms of the catalog (spec 001, `registry/catalog.json`); keep component, hedge and forward-looking terms in the lexicon. Test that every term the first version recognised is still recognised for the same predicate.
- [x] T036 Tests for the gate on atoms: the five acceptance scenarios of Story 1, the check-to-type table of the data model, and the order of checks of plan decision 1, each rejection naming its atom and place.
- [x] T037 [delegate: sonnet] Rewrite `tools/claims_from_facts.py` and `tools/corrupt_for_gate.py` to produce atoms (spec 001 data model; this data model), deterministic; the corrupted set keeps at least 10 per kind, the predicate kind replacing the metric kind.
- [x] T038 Rewrite `gate/check.py` (and add `gate/checks.py`) so that checks apply per place type (plan decisions 1–8, 20–21).
- [x] T039 [delegate: haiku] Measure: rerun both generated sets and the 21 hand-written claims; report per kind the corrupted claims caught and the check that caught them, and the correct claims passing, beside the first version's results (84/84 by the expected check, 115/115).
- [x] T040 [P] Tests for the reply model and for turning a reply into a claim of spec 001: quote found, not found, duplicate (same span and predicate), unspecified places, `negated`, company left for the publisher, another company, `financial_figure`.
- [x] T041 [delegate: sonnet] Rewrite `interpret/reply.py` and the claim-building part of `interpret/run.py` until the tests of T040 pass (plan decisions 15–16, 20).
- [x] T042 [delegate: sonnet] Move runs and outcomes to the shared `run` and `outcome` tables of the data model, in spec 001's `store/schema.sql`, with immutability tests; update `interpret/run.py` and its tests (plan decision 14).
- [ ] T043 [delegate: sonnet] Rewrite the matching of `evaluate/tagged.py` for atoms (data model, evaluation report: predicate, base amount, period place) until its tests of T026, rewritten for atoms, pass.
- [x] T044 Write the instructions version 2 (`interpret/prompt.py`): atoms, places, `negated`, `financial_figure`; the reply key now includes the catalog version (plan decisions 12, 22).
- [ ] T045 Update `status.html` with the reproduced gate numbers.

**Checkpoint**: the gate and the path from stored replies work on atoms, with
the first version's gate results reproduced. Phases 4–6 continue from here.

## Phase 4 – Live calls (needs the API key)

- [x] T021 Write the instructions (`interpret/prompt.py`), version 1.
- [x] T022 Implement `interpret/client.py` and `--allow-calls`, with the call limit and the token counts. *Tested against a stand-in for the SDK; not yet run against the model.*
- [ ] T023 Run one development filing; compare the measured cost with the estimate; stop if more than twice.
- [ ] T024 Run the other development filings; tune instructions and context on development filings only, raising the instruction version on every change.
- [ ] T025 Commit the stored replies of the development filings; test that the development run reproduces from them with no call.

**Checkpoint**: development numbers exist; instructions are frozen.

## Phase 5 – Evaluation (Story 3)

- [x] T026 [P] Tests for the tagged comparison on hand-built cases: citing, agreeing, wrong value, wrong period, uncited tag.
- [x] T027 Implement `evaluate/tagged.py`, `evaluate/report.py` and `axiomate evaluate`.
- [ ] T028 Development report.
- [ ] T029 Held-out run, once, with frozen instructions; commit its replies and its report.
- [ ] T030 Draw the prose sample by the fixed rule; present it to the repository owner as yes/no questions; record the answers.
- [ ] T031 Compare every result with its threshold; update `status.html` with the held-out numbers and what they do not cover.

**Checkpoint**: SC-001, SC-002 and SC-006 are measured.

## Phase 6 – Polish

- [ ] T032 Reproducibility: a second full run makes no call and leaves the export identical (SC-005).
- [ ] T033 Quickstart for this feature; run it end to end.
- [ ] T034 Update `README.md`, `specs/verification.md` and `status.html`.

## Dependencies

- Phase 3 needs phase 1. Phase 3a needs phase 3 and spec 001's phase 7.
  Phase 4 needs phase 3a and the API key.
- Phase 5 needs phases 2 and 4. Held-out replies (T029) are produced after T024 is closed.
- If a threshold is missed, the result is reported as it is. Instructions may then be changed only with a new version, and the held-out set counts as used: a new held-out set is needed for the next claim of success.
