# Contract: Command-Line Interface

Every command reads and writes JSON, exits 0 on success and non-zero on
rejection, and on rejection prints `{"error": <code>, "field": <name or null>,
"message": <text>}`. The library exposes the same operations as functions.

The global option `--db <path>` (before the command) names the store file;
the default is `axiomate.db` in the current directory.

## `axiomate ingest <file>`

Options: `--kind`, `--language`, `--format text|html`, `--published-on`, and
the kind's attributes, either as repeated `--attr name=value` or as
`--attributes <file.json>`.

- Success: `{"document_id", "segments": <count>, "created": true|false}`.
  `created` is false when the identical document already existed.
- Errors: `unknown_kind`, `missing_attribute`, `unknown_attribute`,
  `invalid_attribute` (wrong type or value; the attribute is named),
  `missing_provenance` (kind, language, format or publication date absent),
  `invalid_provenance` (the publication date is not a date),
  `schema_invalid` (a malformed `--attr`, or an attributes file that is not a
  JSON object),
  `unsupported_format` (also when the bytes are not UTF-8 text),
  `unsupported_language` (not accepted for the kind, or no segmenter),
  `provenance_conflict`, `empty_document`, `unreadable_file`.

## `axiomate document show <document_id> [--segment N]`

- Success: kind, provenance and attributes, canonical text and segment count;
  or, with `--segment`, `{"document_id", "index", "start", "end", "kind",
  "text"}`.
- Errors: `not_found`.

## `axiomate claim add <claim.json>`

Input: one claim as JSON: `document_id`, `span_start`, `span_end`, `quote`,
`said_on`, `tree`, `atoms` (each with `predicate`, optional trigger span and
`tense`, and `arguments` keyed by place number, each with `state` and `value`
and an optional span), and optional `flags` and `assumptions` arrays.
`status`, `segment_index` and `catalog_version` may be left out: they are
worked out by the store, and if given must agree. Numbers may be written as
JSON numbers or as text; they are read exactly. To correct a claim, pass
`--supersedes <claim_id>`.

- Success: `{"claim_id", "version", "status", "created"}`.
- Errors: `schema_invalid` (with the field; also when the file is not JSON or
  the tree is malformed), `unknown_predicate`, `unknown_place`,
  `missing_place`, `invalid_value` (the atom and place are named),
  `unspecified_without_flag`, `assumed_without_assumption`,
  `absent_required_place`, `status_mismatch`, `document_not_found`,
  `said_on_mismatch`, `span_outside_segment`, `span_mismatch`, `claim_exists`,
  `not_found` (the claim named by `--supersedes`), `unreadable_file`.

## `axiomate claim list --predicate <id> [--arg <place.path>=<value> ...]`

Examples: `--arg 1.id=0001318568 --arg 2.fiscal_year=2024 --arg 2.fiscal_period=Q1`.
Options: `--all-versions` (default returns only the latest version of each claim).

- Success: an array of claims whose tree holds an atom of the predicate whose
  arguments match every `--arg`, with atoms, flags and assumptions, in the
  stable order defined in the plan. An empty array when nothing matches.
  Company keys may be given without leading zeros.
- A claim is found through its latest version: one corrected to another
  period no longer answers for the old period, unless `--all-versions` is set.
- Errors: `schema_invalid` (a malformed `--arg`), `unknown_predicate`,
  `unknown_place`.

## `axiomate claim source <claim_id> [--version N]`

- Success: `{"claim_id", "version", "document_id", "published_on",
  "segment_index", "segment_text", "span_start", "span_end", "quote"}`. The
  latest version unless one is named.
- Errors: `not_found`.

## `axiomate export`

- Success: a canonical, deterministic dump of the whole store, used to compare
  two runs.
