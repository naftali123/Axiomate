-- Axiomate store, schema version 3 (plan decisions 1-4, 10, 11, 17).
-- One script creates the whole store; there are no upgrade steps.
-- Every table is append-only: triggers at the end refuse updates and deletes.
-- JSON columns hold canonical JSON; decimals inside them are text, so no precision is lost.

CREATE TABLE document (
    id                TEXT PRIMARY KEY CHECK (length(id) = 64),
    kind              TEXT NOT NULL CHECK (length(kind) > 0),
    language          TEXT NOT NULL CHECK (length(language) > 0),
    format            TEXT NOT NULL CHECK (format IN ('text', 'html')),
    published_on      TEXT NOT NULL,
    attributes        TEXT NOT NULL CHECK (json_valid(attributes)),
    registry_version  TEXT NOT NULL,
    original          BLOB NOT NULL,
    canonical_text    TEXT NOT NULL,
    extractor_version TEXT NOT NULL,
    segmenter_version TEXT NOT NULL
) STRICT;

CREATE INDEX document_publisher_cik ON document (json_extract(attributes, '$.publisher_cik'));

CREATE TABLE segment (
    document_id TEXT NOT NULL REFERENCES document (id),
    idx         INTEGER NOT NULL CHECK (idx >= 0),
    start       INTEGER NOT NULL CHECK (start >= 0),
    end         INTEGER NOT NULL,
    kind        TEXT NOT NULL CHECK (kind IN ('sentence', 'table_row', 'heading')),
    PRIMARY KEY (document_id, idx),
    CHECK (end > start)
) STRICT;

CREATE TABLE claim (
    id              TEXT NOT NULL CHECK (length(id) = 64),
    version         INTEGER NOT NULL CHECK (version >= 1),
    catalog_version TEXT NOT NULL,
    document_id     TEXT NOT NULL,
    segment_index   INTEGER NOT NULL,
    span_start      INTEGER NOT NULL CHECK (span_start >= 0),
    span_end        INTEGER NOT NULL,
    quote           TEXT NOT NULL CHECK (length(quote) > 0),
    said_on         TEXT NOT NULL,
    tree            TEXT NOT NULL CHECK (json_valid(tree)),
    status          TEXT NOT NULL CHECK (status IN ('formal', 'formal-with-assumptions', 'not-formalizable')),
    PRIMARY KEY (id, version),
    FOREIGN KEY (document_id, segment_index) REFERENCES segment (document_id, idx),
    CHECK (span_end > span_start)
) STRICT;

CREATE TABLE atom (
    claim_id      TEXT NOT NULL,
    claim_version INTEGER NOT NULL,
    idx           INTEGER NOT NULL CHECK (idx >= 0),
    predicate     TEXT NOT NULL CHECK (length(predicate) > 0),
    trigger_start INTEGER,
    trigger_end   INTEGER,
    tense         TEXT NOT NULL CHECK (tense IN ('past', 'present', 'future', 'none')),
    PRIMARY KEY (claim_id, claim_version, idx),
    FOREIGN KEY (claim_id, claim_version) REFERENCES claim (id, version)
) STRICT;

CREATE INDEX atom_predicate ON atom (predicate);

CREATE TABLE argument (
    claim_id      TEXT NOT NULL,
    claim_version INTEGER NOT NULL,
    atom_index    INTEGER NOT NULL,
    place         INTEGER NOT NULL CHECK (place >= 1),
    state         TEXT NOT NULL CHECK (state IN ('given', 'assumed', 'unspecified', 'absent')),
    value         TEXT CHECK (value IS NULL OR json_valid(value)),
    span_start    INTEGER,
    span_end      INTEGER,
    PRIMARY KEY (claim_id, claim_version, atom_index, place),
    FOREIGN KEY (claim_id, claim_version, atom_index) REFERENCES atom (claim_id, claim_version, idx),
    CHECK ((value IS NOT NULL) = (state IN ('given', 'assumed')))
) STRICT;

CREATE TABLE flag (
    claim_id      TEXT NOT NULL,
    claim_version INTEGER NOT NULL,
    seq           INTEGER NOT NULL CHECK (seq >= 0),
    reason        TEXT NOT NULL CHECK (reason IN ('unresolved_reference', 'underspecified_time', 'vague_quantity', 'implicit_scope', 'unmapped_metric', 'missing_background', 'hedged_or_conditional', 'reported_speech', 'figurative', 'opinion')),
    atom_index    INTEGER,
    place         INTEGER,
    resolved      INTEGER NOT NULL CHECK (resolved IN (0, 1)),
    note          TEXT,
    PRIMARY KEY (claim_id, claim_version, seq),
    FOREIGN KEY (claim_id, claim_version) REFERENCES claim (id, version)
) STRICT;

CREATE TABLE assumption (
    claim_id      TEXT NOT NULL,
    claim_version INTEGER NOT NULL,
    seq           INTEGER NOT NULL CHECK (seq >= 0),
    statement     TEXT NOT NULL CHECK (length(statement) > 0),
    atom_index    INTEGER,
    place         INTEGER,
    origin        TEXT NOT NULL CHECK (origin IN ('context_store', 'model', 'human')),
    PRIMARY KEY (claim_id, claim_version, seq),
    FOREIGN KEY (claim_id, claim_version) REFERENCES claim (id, version)
) STRICT;

-- Runs of a producer over a document and the outcome of each candidate it proposed (specs 002 and 005).
CREATE TABLE run (
    id                  TEXT PRIMARY KEY CHECK (length(id) = 64),
    producer            TEXT NOT NULL CHECK (producer IN ('financial', 'formal')),
    document_id         TEXT NOT NULL REFERENCES document (id),
    instruction_version TEXT NOT NULL,
    model               TEXT NOT NULL,
    catalog_version     TEXT NOT NULL,
    rules_version       TEXT NOT NULL CHECK (json_valid(rules_version)),
    segments_selected   INTEGER NOT NULL CHECK (segments_selected >= 0),
    calls_made          INTEGER NOT NULL CHECK (calls_made >= 0),
    replies_reused      INTEGER NOT NULL CHECK (replies_reused >= 0),
    replies_failed      INTEGER NOT NULL CHECK (replies_failed >= 0)
) STRICT;

CREATE TABLE outcome (
    run_id        TEXT NOT NULL REFERENCES run (id),
    segment_index INTEGER NOT NULL,
    reply_key     TEXT NOT NULL CHECK (length(reply_key) = 64),
    seq           INTEGER NOT NULL CHECK (seq >= 0),
    outcome       TEXT NOT NULL CHECK (outcome IN ('passed', 'flagged', 'rejected')),
    "check"       TEXT,
    atom_index    INTEGER,
    place         INTEGER,
    claim_id      TEXT,
    PRIMARY KEY (run_id, segment_index, seq),
    CHECK ((outcome = 'rejected') = (claim_id IS NULL)),
    CHECK (outcome != 'passed' OR "check" IS NULL)
) STRICT;

CREATE TRIGGER document_no_update BEFORE UPDATE ON document
BEGIN SELECT RAISE(ABORT, 'immutable: document rows cannot be updated'); END;
CREATE TRIGGER document_no_delete BEFORE DELETE ON document
BEGIN SELECT RAISE(ABORT, 'immutable: document rows cannot be deleted'); END;

CREATE TRIGGER segment_no_update BEFORE UPDATE ON segment
BEGIN SELECT RAISE(ABORT, 'immutable: segment rows cannot be updated'); END;
CREATE TRIGGER segment_no_delete BEFORE DELETE ON segment
BEGIN SELECT RAISE(ABORT, 'immutable: segment rows cannot be deleted'); END;

CREATE TRIGGER claim_no_update BEFORE UPDATE ON claim
BEGIN SELECT RAISE(ABORT, 'immutable: claim rows cannot be updated'); END;
CREATE TRIGGER claim_no_delete BEFORE DELETE ON claim
BEGIN SELECT RAISE(ABORT, 'immutable: claim rows cannot be deleted'); END;

CREATE TRIGGER atom_no_update BEFORE UPDATE ON atom
BEGIN SELECT RAISE(ABORT, 'immutable: atom rows cannot be updated'); END;
CREATE TRIGGER atom_no_delete BEFORE DELETE ON atom
BEGIN SELECT RAISE(ABORT, 'immutable: atom rows cannot be deleted'); END;

CREATE TRIGGER argument_no_update BEFORE UPDATE ON argument
BEGIN SELECT RAISE(ABORT, 'immutable: argument rows cannot be updated'); END;
CREATE TRIGGER argument_no_delete BEFORE DELETE ON argument
BEGIN SELECT RAISE(ABORT, 'immutable: argument rows cannot be deleted'); END;

CREATE TRIGGER flag_no_update BEFORE UPDATE ON flag
BEGIN SELECT RAISE(ABORT, 'immutable: flag rows cannot be updated'); END;
CREATE TRIGGER flag_no_delete BEFORE DELETE ON flag
BEGIN SELECT RAISE(ABORT, 'immutable: flag rows cannot be deleted'); END;

CREATE TRIGGER assumption_no_update BEFORE UPDATE ON assumption
BEGIN SELECT RAISE(ABORT, 'immutable: assumption rows cannot be updated'); END;
CREATE TRIGGER assumption_no_delete BEFORE DELETE ON assumption
BEGIN SELECT RAISE(ABORT, 'immutable: assumption rows cannot be deleted'); END;

CREATE TRIGGER run_no_update BEFORE UPDATE ON run
BEGIN SELECT RAISE(ABORT, 'immutable: run rows cannot be updated'); END;
CREATE TRIGGER run_no_delete BEFORE DELETE ON run
BEGIN SELECT RAISE(ABORT, 'immutable: run rows cannot be deleted'); END;

CREATE TRIGGER outcome_no_update BEFORE UPDATE ON outcome
BEGIN SELECT RAISE(ABORT, 'immutable: outcome rows cannot be updated'); END;
CREATE TRIGGER outcome_no_delete BEFORE DELETE ON outcome
BEGIN SELECT RAISE(ABORT, 'immutable: outcome rows cannot be deleted'); END;
