# Data Model: Document Store and Claim Foundation

All records are immutable once written. Identifiers are derived from content,
never random and never time-based. The set of tables is fixed: a new domain,
document kind or predicate adds registry entries, not tables.

## Registries (versioned files in the repository)

### Document kinds (`registry/kinds.json`)

| Field | Notes |
|---|---|
| kind | Key, e.g. `filing`, `wikipedia` |
| languages | Languages accepted for this kind |
| formats | `text`, `html` |
| attributes | Each with a name, a type (`string`, `integer`, `date`, `enum` with its values) and whether it is required |

Version 1 holds `filing`:

| Attribute | Type | Required |
|---|---|---|
| publisher_cik | string, ten digits (shorter keys are zero-padded) | yes |
| document_type | enum: `earnings_release`, `annual_report`, `quarterly_report`, `investor_statement`, `other` | yes |
| fiscal_year | integer | no |
| fiscal_period | enum: `Q1`–`Q4`, `H1`, `9M`, `FY` | no |

Spec 005 adds `wikipedia` (article, revision id, retrieval date) and
`constructed` (author, purpose).

### Predicate catalog (`registry/catalog.json`)

| Field | Notes |
|---|---|
| id | Key, e.g. `net_income` |
| domain | e.g. `financial`, `general` |
| glosses | Per language |
| places | Numbered from 1; each with role, value type, required, and constraints: `units` for `amount`, `values` for `enum`, `schemes` for `entity` |
| triggers | Optional; word forms that express the predicate, each with its tense (used by spec 005) |

Version 1 holds the four financial predicates and `financial_figure`, for a
figure that belongs to none of them (spec 002 always flags it
`unmapped_metric`). All share the first six places; `financial_figure` adds a
seventh:

| Place | Role | Type | Required | Constraints |
|---|---|---|---|---|
| x1 | company | entity | yes | scheme `cik` |
| x2 | period | period | yes | |
| x3 | amount | amount | yes | `revenue`, `net_income`, `operating_cash_flow`: unit `currency`; `earnings_per_share`: `currency_per_share`; all also `percent` for a change |
| x4 | basis | enum | yes | `reported`, `adjusted` |
| x5 | nature | enum | yes | `actual`, `guidance`, `forecast` |
| x6 | baseline | period | no | present only when x3 is a change against that period |
| x7 | label | text | yes | `financial_figure` only: the words naming the figure ("rental revenue") |

Each financial predicate lists its English trigger terms ("net income", "net
loss", …), all with tense `none`; spec 002's gate reads the predicate's
evidence from them.

## Value types (fixed by this specification)

Values are canonical JSON. Decimals are text in one plain form (`1.80` becomes
`1.8`, `.71` becomes `0.71`), never floats.

| Type | Shape | Rules |
|---|---|---|
| `entity` | `{"scheme": "cik", "id": "0001318568"}` or `{"span": [s, e]}` | Scheme from the place's list |
| `amount` | `{"precision", "low", "high", "stated", "scale", "unit", "currency"}` | Precision: `exact`, `approximate`, `at_least`, `at_most`, `range`. `low` ≤ `high`, equal unless a range; base units; negative for a loss or a decrease. `stated`: the figure as written, never negative. Scale: `units`, `thousands`, `millions`, `billions`. Unit: `currency`, `currency_per_share`, `percent`, from the place's list. Currency: ISO 4217, required unless the unit is `percent` |
| `period` | `{"kind", "fiscal_year", "fiscal_period", "start", "end"}` | Kind `duration` or `instant`; `start` ≤ `end` |
| `enum` | `"reported"` | One of the place's values |
| `text` | `{"span": [s, e]}` | The span lies inside the claim's segment |

## Document

| Field | Type | Notes |
|---|---|---|
| id | text | SHA-256 of the original bytes |
| kind | text | A key of the kind registry |
| language | text | One of the kind's languages |
| format | enum | `text`, `html` |
| published_on | date | Required; what every claim records as `said_on` |
| attributes | JSON | Checked against the kind's entry |
| registry_version | text | Version of the kind registry used |
| original | bytes | Exactly as ingested |
| canonical_text | text | What all offsets refer to |
| extractor_version, segmenter_version | text | Versions of the rules |

Rules: identical bytes with identical kind, language, format, publication date
and attributes return the existing record; identical bytes with any of these
different are rejected (`provenance_conflict`). Lookups by an attribute use an
index on its JSON path, e.g. `attributes.publisher_cik`.

## Segment

| Field | Type | Notes |
|---|---|---|
| document_id | text | |
| index | integer | Position in the document, from 0 |
| start, end | integer | Character offsets in the canonical text |
| kind | enum | `sentence`, `table_row`, `heading` |

Rules: segments do not overlap and are ordered by offset.

## Claim

| Field | Type | Notes |
|---|---|---|
| id | text | See identity below; stable across versions |
| version | integer | From 1; a correction adds the next version |
| catalog_version | text | Version of the catalog the claim conforms to |
| document_id | text | Source document |
| segment_index | integer | Source segment |
| span_start, span_end | integer | Offsets of the quote in the canonical text |
| quote | text | Must equal the canonical text between the offsets |
| said_on | date | Must equal the document's publication date |
| tree | JSON | The formula: `{"atom": i}` leaves; `{"op", "cue"?, "args"}` nodes |
| status | enum | `formal`, `formal-with-assumptions`, `not-formalizable`; derived |

`op` is one of `not` (one argument), `and`, `or` (two or more), `implies`,
`iff` (two, in order). `cue` is an optional `[start, end]` span.

## Atom

| Field | Type | Notes |
|---|---|---|
| claim_id, claim_version | text, integer | |
| index | integer | The `i` of `{"atom": i}`, from 0 |
| predicate | text | A catalog id |
| trigger_start, trigger_end | integer | Optional span of the word that expresses the predicate |
| tense | enum | `past`, `present`, `future`, `none` |

## Argument

| Field | Type | Notes |
|---|---|---|
| claim_id, claim_version, atom_index | | |
| place | integer | A place of the atom's predicate |
| state | enum | `given`, `assumed`, `unspecified`, `absent` |
| value | JSON | Of the place's type; for `given` and `assumed`; null otherwise |
| span_start, span_end | integer | Optional: where the value is read in the text |

Every place of the predicate has exactly one argument row. `absent` only for a
place that is not required. `assumed` requires an assumption naming the atom
and place. `unspecified` on a required place requires an unresolved flag
naming the atom and place.

## Flag

| Field | Type | Notes |
|---|---|---|
| claim_id, claim_version, seq | | |
| reason | enum | See list below |
| atom_index, place | integer | Optional: what the flag concerns; neither means the whole claim |
| resolved | boolean | |
| note | text | Optional |

Reason codes: `unresolved_reference`, `underspecified_time`, `vague_quantity`,
`implicit_scope`, `unmapped_metric`, `missing_background`,
`hedged_or_conditional`, `reported_speech`, `figurative`, `opinion`. Spec 005
adds the codes of its gate.

## Assumption

| Field | Type | Notes |
|---|---|---|
| claim_id, claim_version, seq | | |
| statement | text | What was assumed |
| atom_index, place | integer | Optional: what it supports |
| origin | enum | `context_store`, `model`, `human` |

## Status derivation

1. Any unresolved flag → `not-formalizable`.
2. Otherwise, any assumption → `formal-with-assumptions`.
3. Otherwise → `formal`.

## Identity and versions

- The claim id is the SHA-256 of `document_id:span_start:span_end:predicates`,
  where `predicates` is the sorted, comma-joined set of predicate ids in the
  tree, at first submission.
- The identical claim submitted again returns the stored one. A different
  claim for the same id is refused (`claim_exists`) unless sent as a
  correction, which adds the next version under the same id even if it changes
  the span or the predicates.

## Order of checks

Schema shape → catalog (predicate, places, types, constraints) → argument
states (flags and assumptions present where required) → status → document →
`said_on` → segment containment → quote and every other span. The first
failure is the one reported.

## Relationships

```
Document 1 ── * Segment
Document 1 ── * Claim (through its span)
Claim    1 ── * Atom 1 ── * Argument
Claim    1 ── * Flag
Claim    1 ── * Assumption
```
