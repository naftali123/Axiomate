# Feature Specification: Document Store and Claim Foundation

**Feature**: `001-claim-foundation`
**Created**: 2026-11-11
**Status**: Approved 2026-11-12 · Implemented 2026-11-13 · Revision approved
2026-12-13 (generic store: documents carry a kind and attributes; claims are
formulas over catalog predicates). The code still follows the earlier version
until the revision tasks (phase 7) are done.
**Domains**: corporate financial disclosures; general Hebrew text (spec 005)

## Purpose

Every later stage of Axiomate depends on two things being trustworthy: the
stored text of a document, and the structured claims that point into it. This
feature delivers both foundations. It covers pipeline stages 1 (ingestion) and
5 (claim store), and defines the structures that every domain shares:

- **Documents** of any kind, with the provenance their kind requires.
- **A predicate catalog**: every kind of fact Axiomate can record – "net
  income of a company for a period", "a person travels to a place" – is a
  predicate with numbered, typed places.
- **Claims**: a claim is a formula grounded in one span of text – one atom,
  or atoms joined by logical connectives. A financial figure is a claim with a
  single atom of a financial predicate.

A new domain or a new kind of fact adds entries to the registries, not tables
or columns.

## User Scenarios

### Story 1 – Ingest a document with its provenance (Priority: P1)

A user adds a document – a company filing, a Wikipedia extract – with its
kind and the provenance that kind requires. The system stores it unchanged
and makes every sentence individually addressable.

**Why this priority**: nothing can be claimed, traced or compared without a
stable source text.

**Independent test**: ingest one document of each kind, then retrieve it and
any of its sentences by address and confirm the text is identical to the
original.

**Acceptance scenarios**:

1. **Given** a document with its kind and complete provenance, **when** it is
   ingested, **then** it is stored with a content hash and each sentence has a
   stable address.
2. **Given** a document that was already ingested, **when** the identical
   content is ingested again with the same provenance, **then** no second copy
   is created and the existing record is returned.
3. **Given** a document whose provenance lacks an attribute its kind requires,
   or has one its kind does not define, **when** it is ingested, **then** it is
   rejected with a message naming the attribute.
4. **Given** a stored document, **when** anyone attempts to alter it, **then**
   the attempt is refused.
5. **Given** an HTML document, **when** it is ingested, **then** its visible
   text is stored and addressable, and the original file is retrievable.

### Story 2 – Record a claim grounded in the text (Priority: P2)

A claim is submitted as a formula with a pointer to the exact span of text it
comes from. For a financial figure the formula is one atom, for example
`net_income(x1 = company 0001318568, x2 = fiscal Q1 2024, x3 = 8.2 million
USD, x4 = reported, x5 = actual)`. The system accepts it only if every
predicate and place exists in the catalog, every value has the type its place
requires, and every span exists verbatim in the stored document.

**Why this priority**: constitution principle II requires every claim to trace
to the text; enforcing this at the point of storage protects everything
downstream.

**Independent test**: submit well-formed claims – single atoms and formulas
with connectives – and malformed ones, and confirm only the well-formed claims
are stored.

**Acceptance scenarios**:

1. **Given** a complete claim whose spans match the document, **when** it is
   submitted, **then** it is stored with a formalization status.
2. **Given** a claim whose quoted span does not appear verbatim at the stated
   address, **when** it is submitted, **then** it is rejected.
3. **Given** a claim that uses a predicate or a place not in the catalog, or a
   value of the wrong type for its place, **when** it is submitted, **then** it
   is rejected, naming the atom and place.
4. **Given** a claim that leaves a required place unspecified with no flag
   covering it, **when** it is submitted, **then** it is rejected.
5. **Given** a stored claim, **when** a correction is submitted, **then** a new
   version is created and the earlier version remains retrievable.
6. **Given** a claim that relies on information not literally in the text,
   **when** it is submitted, **then** that information is stored as a named
   assumption with its origin, and the status is `formal-with-assumptions`.
7. **Given** a claim with connectives (for example `(p ∧ q) → r`), **when** it
   is stored and retrieved, **then** the formula comes back unchanged.

### Story 3 – Find claims and trace them back (Priority: P3)

A user asks for all claims with a given predicate and given argument values –
for example net income of one company for one fiscal period – and for any
claim can see the exact sentence, document and publication date it came from.

**Why this priority**: this is the lookup the matching stage will be built
on, and the first point at which a human can audit the store.

**Independent test**: store claims for two companies and two periods, query
for one combination and confirm exactly the expected claims return, each with
its source sentence.

**Acceptance scenarios**:

1. **Given** stored claims, **when** queried by predicate and argument values,
   **then** only claims with a matching atom are returned, in a stable order.
2. **Given** any stored claim, **when** its source is requested, **then** the
   exact span, document and publication date are returned.
3. **Given** a claim with flags or assumptions, **when** it is retrieved,
   **then** they are returned with it.

### Edge cases

- The same figure appears twice in one document (headline and table).
- A period is stated relatively ("the prior-year quarter").
- A value is a range, a bound ("at least") or an approximation ("roughly").
- A figure is restated in a later document for an earlier period.
- A company's fiscal year does not match the calendar year.
- A company changes its name or is acquired.
- A figure is stated as a change against an earlier period.
- A statement is denied ("did not exceed"): the atom is under a negation.
- Two kinds of document hold the identical bytes with different provenance.

## Requirements

### Functional requirements – documents

- **FR-001**: The system MUST store each document with its kind, language,
  format, publication date, a content hash, and the attributes its kind
  requires.
- **FR-002**: Stored documents MUST be immutable.
- **FR-003**: The system MUST NOT store duplicate copies of identical content;
  identical bytes with different provenance MUST be rejected.
- **FR-004**: The system MUST split each document into segments by a
  deterministic method chosen by the document's language, and give each a
  stable address.
- **FR-005**: The system MUST keep a versioned **registry of document kinds**:
  for each kind, its attributes with their types, which are required, and the
  languages and formats it accepts. A document MUST be rejected if its
  attributes do not match its kind's entry.
- **FR-006**: The system MUST accept documents as plain text or HTML. For HTML,
  the stored text is the visible text, extracted by a deterministic method,
  and the original file is kept alongside it.
- **FR-007**: A document MUST be rejected if no segmenter exists for its
  language. This feature provides English; spec 005 adds Hebrew.

### Functional requirements – catalog

- **FR-008**: The system MUST keep a versioned **predicate catalog**. Each
  predicate has an id, a domain, glosses, and numbered places; each place has
  a role, a value type, whether it is required, and the constraints of its
  type (allowed units, allowed enumeration values).
- **FR-009**: Value types are a fixed set defined by this feature: `entity`,
  `amount`, `period`, `enum` and `text` (see the data model). Adding a type is
  a change to this specification; adding predicates is not.
- **FR-010**: The catalog MUST contain, for the financial domain, the
  predicates `revenue`, `net_income`, `earnings_per_share` and
  `operating_cash_flow`, each with the places company, period, amount, basis,
  nature and an optional baseline period; and `financial_figure`, with the same
  places and a label, for a figure that belongs to none of them.

### Functional requirements – claims

- **FR-011**: A claim MUST be a formula: a tree whose leaves are atoms and
  whose inner nodes are `not`, `and`, `or`, `implies` or `iff`. A connective
  MAY carry the span of its cue word.
- **FR-012**: An atom MUST name one catalog predicate and give, for each place,
  exactly one of: a value of the place's type; an assumption that supplies the
  value; *unspecified*; or, for a place that is not required, *absent*. An
  atom or a value MAY carry the span it was read from.
- **FR-013**: The system MUST accept a claim only if its quoted span appears
  verbatim at the stated address, and every other span it carries lies inside
  the same segment and matches the stored text.
- **FR-014**: A required place MAY be *unspecified* only if an unresolved flag
  on the claim names that atom and place. The claim is then
  `not-formalizable`.
- **FR-015**: Every claim MUST record the date it was said (the document's
  publication date) and the catalog version it conforms to (principle VI: the
  period it is about is a place of its predicate).
- **FR-016**: Every claim MUST carry one derived status: `formal`,
  `formal-with-assumptions` or `not-formalizable`.
- **FR-017**: The system MUST store flags (with reason codes) and assumptions
  (with origin: context store, model or human), each naming the atom and
  place it concerns, or the claim as a whole.
- **FR-018**: Claims MUST be immutable; a correction creates a new version and
  preserves the old one.
- **FR-019**: The system MUST return claims by predicate and argument values,
  in a stable order.
- **FR-020**: The same inputs MUST always produce the same stored result.

### Value types

| Type | Holds |
|---|---|
| `entity` | An identifier with its scheme (for companies: `cik`), or a quoted span naming the entity |
| `amount` | Precision (exact, approximate, at least, at most, range), low and high values in base units, the value and scale as stated, unit, currency |
| `period` | Kind (duration or instant), fiscal year and fiscal period, start and end dates |
| `enum` | One value from the list the place allows |
| `text` | A quoted span of the sentence |

### Key entities

- **Document**: an immutable text with its kind, provenance attributes and a
  content hash.
- **Segment**: an addressable unit of a document.
- **Document kind**: a registry entry fixing the attributes a kind requires.
- **Predicate**: a catalog entry with numbered, typed places.
- **Claim**: a formula grounded in one span, with flags, assumptions and a
  derived status; versioned.
- **Atom**: a predicate with an argument, an assumption, *unspecified* or
  *absent* for each place.
- **Flag**: a reason a claim, atom or place is hard to formalize.
- **Assumption**: something a claim relies on that the text does not state.

## Out of scope

- PDF input.
- Extracting claims from text automatically (stages 2, specs 002 and 005).
- Checks beyond the catalog, the types and span grounding (rest of stage 3).
- Context resolution, matching, comparison, review (stages 4, 6, 7, 8).
- A registry of companies and their renames; claims name companies by key.

## Success criteria

- **SC-001**: A document retrieved after ingestion is byte-for-byte identical
  to what was ingested, in 100% of cases.
- **SC-002**: Ingesting the same content any number of times yields exactly
  one stored document.
- **SC-003**: 100% of stored claims have spans that match the stored text
  verbatim.
- **SC-004**: 100% of malformed or ungrounded claims in the test set are
  rejected, each with the expected code.
- **SC-005**: Running the same ingestion and claim submissions twice produces
  identical stores.
- **SC-006**: For any stored claim, the source sentence can be shown in one
  lookup.
- **SC-007**: Every claim in the test set, including formulas with
  connectives, is returned exactly as submitted.

## Verification

This feature covers stages 1 and 5. The project-wide strategy is in
[../verification.md](../verification.md).

| What is verified | Method | Data | Threshold |
|---|---|---|---|
| Stored text is unchanged (SC-001) | Ingest, retrieve, compare bytes | Ten real filings | 100% |
| Duplicates are not stored (SC-002) | Ingest each filing three times | Ten real filings | One record each |
| Sentences are split correctly | Compare with confirmed boundary labels | At least 200 labelled segments from the filings, confirmed by independent cross-check, with a person deciding the disputed ones | ≥ 98% of boundaries |
| Figures survive HTML extraction | Each figure tagged in the filing for the four metrics must appear in the stored text | HTML filings and the structured figures embedded in them | 100% |
| Provenance is checked by kind | Submit documents with each attribute missing, extra, or of the wrong type | Generated from the filing provenance | 100% rejected, attribute named |
| Good claims are accepted | Submit hand-written claims | The 21 claims of the first version, rewritten as atoms, each checked against the structured figures embedded in the filing where available; plus at least 10 formulas with connectives | 100%, with the expected status |
| Bad claims are rejected (SC-004) | Submit corrupted copies of the good claims | At least 5 corrupted claims per rejection code, from a deterministic generator | 100%, each with the expected code |
| Formulas round-trip (SC-007) | Store, retrieve, compare | All good claims | 100% identical |
| Nothing can be altered | Attempt updates and deletes on every table | Any stored data | 100% refused |
| Runs are reproducible (SC-005) | Two fresh runs, compare exports | All of the above | Identical |

**Data collection**

- The ten filings, their embedded figures and the 241 confirmed sentence
  boundaries of the first version are reused unchanged.
- The 21 hand-written claims are rewritten in the atom form by a script and
  each rewrite is checked against the original claim field by field.
- The formulas with connectives are written by hand from sentences of the
  filings.
- Bad claims are generated from the good ones.

All of this is development data. Held-out data is not needed until a stage
produces precision and coverage numbers.

## Clarifications

Resolved on 2026-11-12:

- **Unformalizable claims** (found during planning): a required value may be
  missing if a flag names it (now FR-014).
- **Input formats**: plain text and HTML. PDF is out of scope.
- **Metrics**: a fixed list for the first version – revenue, net income,
  earnings per share, operating cash flow (now catalog predicates, FR-010).

Resolved on 2026-12-13 (revision):

- **Generic store instead of a table per case.** Document provenance that only
  one kind has lives in the document's attributes, checked against the kind
  registry; facts of any domain are atoms of catalog predicates. Reason:
  adding a domain or a metric must not add tables. Rejected: a table per
  document kind and a claim table per domain (grows with every case); one
  generic attribute-value table for everything (loses the typed structure
  that the checks rely on).
- **Polarity** is a negation node in the formula, no longer a field.
- **Comparison** is the optional baseline place: present for a change against
  an earlier period, absent for an absolute figure.
- **Languages** are accepted per document kind and require a segmenter.
- **No migration.** The project is still being planned; stores built with the
  first version are discarded and rebuilt.

## Constitution check

- II (traceability): FR-013, SC-003, SC-006.
- III (no silent assumptions): FR-012, FR-017, Story 2 scenario 6.
- IV (flag rather than guess): FR-014, FR-016, FR-017.
- V (reproducibility): FR-003, FR-004, FR-020, SC-005.
- VI (time-indexed claims): FR-015.
- VIII (verification): the Verification section above; method, data and
  thresholds are fixed before the revision is built.
- IX (status page): `status.html` updated in the same change.
