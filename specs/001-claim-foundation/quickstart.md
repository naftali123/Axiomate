# Quickstart: Document Store and Claim Foundation

This walk-through doubles as the manual acceptance test for the feature.

*Revised 2026-12-13 for the generic store and run end to end against the
revision on 2026-12-15 (task T053). Run it in an empty directory: the store is
`axiomate.db` there.*

## 1. Ingest a document (Story 1)

```bash
axiomate ingest tests/fixtures/documents/everi_2024q1_10q.html \
  --kind filing --language en --format html --published-on 2024-05-08 \
  --attr publisher_cik=0001318568 --attr document_type=quarterly_report \
  --attr fiscal_year=2024 --attr fiscal_period=Q1
```

Expect `{"document_id": …, "segments": 1099, "created": true}`. Run it again
and expect the same id with `"created": false`. Leave out `--attr publisher_cik=…` and expect
`missing_attribute` with field `attributes.publisher_cik` (exit code 1).

## 2. Look at a sentence

```bash
axiomate document show <document_id> --segment 3
```

Expect the segment's text, kind and character offsets (segment 3 is the
heading `FORM 10-Q`, offsets 72 to 81). Without `--segment` the command prints
the provenance, attributes and whole canonical text.

## 3. Record a claim (Story 2)

```bash
axiomate claim add my_claim.json
```

`my_claim.json` holds `document_id`, `span_start`, `span_end`, `quote`,
`said_on`, the tree `{"atom": 0}` and one atom of `net_income` with its six
places. Build it from the fixture, which holds the claim without the document
id and offsets:

```bash
python3 - <<'EOF'
import json, subprocess
doc_id = "<document_id>"
fx = json.load(open("tests/fixtures/claims/good/everi_2024q1_net_income.json"))
text = json.loads(subprocess.check_output(["axiomate", "document", "show", doc_id]))["canonical_text"]
start = text.index(fx["quote"])
json.dump({"document_id": doc_id, "span_start": start, "span_end": start + len(fx["quote"]),
           "quote": fx["quote"], **{k: fx["claim"][k] for k in ("said_on", "tree", "atoms")}},
          open("my_claim.json", "w"))
EOF
```

Expect `{"claim_id": …, "version": 1, "status": "formal", "created": true}`.
Change one character of the quote in the file, submit again and expect
`span_mismatch` (field `quote`, exit code 1).

## 4. Find and trace (Story 3)

```bash
axiomate claim list --predicate net_income \
  --arg 1.id=0001318568 --arg 2.fiscal_year=2024 --arg 2.fiscal_period=Q1
```

```bash
axiomate claim source <claim_id>
```

Expect the claim (an array of one, with its atoms), then the document id, the
publication date (2024-05-08), the segment's full sentence and the quote with
its offsets.

## 5. Check reproducibility

Repeat steps 1–3 in a fresh store (`axiomate --db other.db ...`; the option
goes before the command), run `axiomate export` in both, and expect the two
outputs to be identical.
