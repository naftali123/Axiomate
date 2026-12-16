# Data Model: Claim Interpretation and Validation Gate

The document, claim, atom, argument, flag and assumption records, the catalog
and the value types are those of spec 001. This feature adds the records
below. All are append-only.

## Model reply (file)

| Field | Type | Notes |
|---|---|---|
| key | text | SHA-256 of instruction version, model id, catalog version and request text |
| instruction_version | text | Version of the instructions |
| catalog_version | text | Version of the catalog the instructions describe |
| model | text | Model id requested |
| served_model | text | Model id the service reported |
| request_text | text | Exactly what was sent: segment and marked context |
| reply | object | The structured reply, unchanged |
| input_tokens, output_tokens | integer | As reported |

A file never changes once written.

## Candidate (inside a reply)

| Field | Notes |
|---|---|
| quote, quote_occurrence | As before: copied from the segment; which occurrence |
| predicate | `revenue`, `net_income`, `earnings_per_share`, `operating_cash_flow` or `financial_figure` |
| negated | true when the text denies the figure; the claim's tree is then `not(atom)` |
| places | A list, each `{"place": n, "state": "given" \| "unspecified" \| "absent", "value": …}`; a value is one of spec 001's value shapes (entity, period, amount, an enum string), or `{"quote": …}` for a text place, which code turns into a span; null unless given. A list of closed shapes, so that the reply schema can be sent as a structured output (every object closed, no open maps) |
| flags | Each with reason, and the place it concerns or none |
| assumptions | Each with statement, and the place it supports or none (the predicate) |

The shape is deliberately looser than the claim rules: any place may be
unspecified. Place 1 (company) may be left unspecified for the system to fill
with the filing's publisher. What is acceptable is decided by the gate and the
claim store, never by the reply format.

## Run (database; shared with spec 005)

| Field | Type | Notes |
|---|---|---|
| id | text | SHA-256 of producer, document id, instruction version, model id, catalog version, rules version |
| producer | enum | `financial` (this feature), `formal` (spec 005) |
| document_id | text | |
| instruction_version, model, catalog_version | text | |
| rules_version | text | Canonical JSON of the versions of the deterministic rules the producer used (this feature: the gate lexicon; spec 005: also its cue lexicon and grammar) |
| segments_selected | integer | |
| calls_made, replies_reused, replies_failed | integer | |

## Outcome (database; shared with spec 005)

| Field | Type | Notes |
|---|---|---|
| run_id | text | |
| segment_index | integer | The segment that was sent |
| reply_key | text | |
| seq | integer | Position of the candidate in the reply |
| outcome | enum | `passed`, `flagged`, `rejected` |
| check | text | The check that decided: `quote`, `schema`, `catalog`, `value`, `sign`, `scale`, `period`, `predicate`, `hedge`, `duplicate`, or empty for `passed`; spec 005 adds its own |
| atom_index, place | integer | What the check concerned; optional |
| claim_id | text | Set when a claim was stored |

Rule: for every run, passed + flagged + rejected equals the number of
candidates in its replies.

## Gate result (in memory)

| Field | Type | Notes |
|---|---|---|
| outcome | enum | As above |
| check, atom_index, place, message | | For a rejection |
| flags | list | Flags the gate adds, each naming its atom and place |

Gate flags use the reason codes of spec 001: `missing_background` (scale
without evidence), `underspecified_time` (period without evidence),
`unmapped_metric` (predicate without evidence, a component of a metric, or
`financial_figure`), `hedged_or_conditional`, `reported_speech`,
`implicit_scope`.

## Which checks apply where

| Check | Applies to |
|---|---|
| `value`, `sign`, `scale`, `hedge` (approximation) | Every `amount` place with a value, given or assumed |
| `period` | Every `period` place with a value, given or assumed |

An assumption on a place excuses only missing evidence (plan decision 8); a
contradiction rejects whatever the state. Places that are unspecified or
absent are not checked.
| `predicate` | The atom's predicate, through its catalog trigger terms |
| `hedge` (forward-looking) | The `nature` place |
| `hedge` (conditional, reported speech) | The claim as a whole |

## Evaluation report (file)

| Field | Notes |
|---|---|
| data set | `development` or `held_out`, with the list of filings |
| instruction_version, model, catalog_version | |
| tagged figures | Count for the four predicates |
| claims citing a tagged figure | Passed claims only |
| precision, coverage, pass rate | Each with numerator, denominator and threshold |
| disagreements | Each wrong claim with its tag and the fields that differ (`predicate`, `value`, `period`, `baseline`, `negated`), for review |

A tag agrees with a claim when the tag's concept maps to the claim's
predicate, the tag's value equals the amount's base value, and the tag's period
equals the period place.

## Split file

`eval/splits.json`: for each evaluation filing, `development` or `held_out`.
A filing never changes sides.
