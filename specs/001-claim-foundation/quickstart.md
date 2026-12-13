# Quickstart: Document Store and Claim Foundation

This walk-through doubles as the manual acceptance test for the feature.

*Revised 2026-12-13 for the generic store; not yet run against the revision
(task T053). The first version was run end to end on 2026-11-13.*

## 1. Ingest a document (Story 1)

```bash
axiomate ingest tests/fixtures/documents/everi_2024q1_10q.html \
  --kind filing --language en --format html --published-on 2024-05-08 \
  --attr publisher_cik=0001318568 --attr document_type=quarterly_report \
  --attr fiscal_year=2024 --attr fiscal_period=Q1
```

Expect a document id and `"created": true`. Run it again and expect the same id
with `"created": false`. Leave out `--attr publisher_cik=…` and expect
`missing_attribute` naming it.

## 2. Look at a sentence

```bash
axiomate document show <document_id> --segment 3
```

Expect the sentence text and its character offsets.

## 3. Record a claim (Story 2)

```bash
axiomate claim add my_claim.json
```

`my_claim.json` holds the document id, the quote and its offsets, the tree
`{"atom": 0}` and one atom of `net_income` with its six places (the files
under `tests/fixtures/claims/good/` show the content; the tests fill in the
offsets). Expect a claim id, version 1 and status `formal`. Change one
character of the quote, submit again and expect `span_mismatch`.

## 4. Find and trace (Story 3)

```bash
axiomate claim list --predicate net_income \
  --arg 1.id=0001318568 --arg 2.fiscal_year=2024 --arg 2.fiscal_period=Q1
```

```bash
axiomate claim source <claim_id>
```

Expect the claim, then the exact sentence and publication date it came from.

## 5. Check reproducibility

Repeat steps 1–3 in a fresh store (`axiomate --db other.db ...`; the option
goes before the command), run `axiomate export` in both, and expect the two
outputs to be identical.
