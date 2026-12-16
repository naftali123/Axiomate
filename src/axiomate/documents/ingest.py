"""Ingestion: provenance and attribute checks against the kind registry, hashing, deduplication and storage."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import date

from axiomate.claims.values import canonical_json
from axiomate.documents.html_text import EXTRACTOR_VERSION, canonical_from_html, canonical_from_text
from axiomate.documents.segmenters import SEGMENTERS
from axiomate.errors import AxiomateError
from axiomate.registry.registry import Attribute, Kinds, load_kinds
from axiomate.store import db

_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass(frozen=True)
class IngestResult:
    document_id: str
    segments: int
    created: bool


def _missing(value: object) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _iso_date(value: object) -> str | None:
    """The date as YYYY-MM-DD, or None if it is not a real date."""
    if isinstance(value, date):
        return value.isoformat()
    if not isinstance(value, str) or not _ISO_DATE.fullmatch(value.strip()):
        return None
    try:
        return date.fromisoformat(value.strip()).isoformat()
    except ValueError:
        return None


def _attribute_value(attribute: Attribute, value: object) -> object:
    """The value in stored form, or raise `invalid_attribute` naming the attribute."""
    field = f"attributes.{attribute.name}"

    def invalid(why: str) -> AxiomateError:
        return AxiomateError("invalid_attribute", f"{attribute.name} {why}", field)

    if attribute.type == "string":
        if not isinstance(value, str):
            raise invalid("must be text")
        text = value.strip()
        if attribute.pattern is not None and not re.fullmatch(attribute.pattern, text):
            raise invalid(f"must match {attribute.pattern}")
        return text.zfill(attribute.zero_pad) if attribute.zero_pad else text
    if attribute.type == "integer":
        if isinstance(value, bool):
            raise invalid("must be an integer")
        if isinstance(value, int):
            number = value
        elif isinstance(value, str) and value.strip().isascii() and value.strip().isdigit():
            number = int(value.strip())
        else:
            raise invalid("must be an integer")
        if (attribute.min is not None and number < attribute.min) or (attribute.max is not None and number > attribute.max):
            raise invalid(f"must be between {attribute.min} and {attribute.max}")
        return number
    if attribute.type == "date":
        iso = _iso_date(value)
        if iso is None:
            raise invalid("must be a date written YYYY-MM-DD")
        return iso
    if value not in (attribute.values or ()):
        raise invalid(f"must be one of {', '.join(attribute.values or ())}")
    return value


def _check_attributes(kind, attributes: object) -> dict:
    if not isinstance(attributes, dict):
        raise AxiomateError("invalid_attribute", "attributes must be an object of names and values", "attributes")
    for name in attributes:
        if name not in kind.attributes:
            raise AxiomateError("unknown_attribute", f"{name!r} is not an attribute of kind {kind.kind}", f"attributes.{name}")
    for attribute in kind.attributes.values():
        if attribute.required and _missing(attributes.get(attribute.name)):
            raise AxiomateError("missing_attribute", f"{attribute.name} is required", f"attributes.{attribute.name}")
    stored = {}
    for attribute in kind.attributes.values():
        value = attributes.get(attribute.name)
        if not _missing(value):
            stored[attribute.name] = _attribute_value(attribute, value)
    return stored


def ingest(conn: sqlite3.Connection, data: bytes, *, kind, language, format, published_on, attributes,
           kinds: Kinds | None = None) -> IngestResult:
    """Store a document unchanged, with its canonical text and segments.

    Identical bytes with identical provenance return the existing record;
    identical bytes with different provenance are refused.
    """
    kinds = load_kinds() if kinds is None else kinds
    for field, value in (("kind", kind), ("language", language), ("format", format), ("published_on", published_on)):
        if _missing(value):
            raise AxiomateError("missing_provenance", f"{field} is required", field)
    entry = kinds.kinds.get(kind)
    if entry is None:
        raise AxiomateError("unknown_kind", f"unknown document kind {kind!r}", "kind")
    if format not in entry.formats:
        raise AxiomateError("unsupported_format", f"kind {kind} accepts the formats {', '.join(entry.formats)}", "format")
    if language not in entry.languages or language not in SEGMENTERS:
        raise AxiomateError("unsupported_language", f"language {language!r} is not supported for kind {kind}", "language")
    published = _iso_date(published_on)
    if published is None:
        raise AxiomateError("invalid_provenance", "published_on must be a date written YYYY-MM-DD", "published_on")
    stored = _check_attributes(entry, attributes)
    try:
        decoded = data.decode("utf-8")
    except UnicodeDecodeError:
        raise AxiomateError("unsupported_format", "the document is not UTF-8 text", "format") from None
    canonical = canonical_from_html(decoded) if format == "html" else canonical_from_text(decoded)
    segmenter_version, segmenter = SEGMENTERS[language]
    segments = segmenter(canonical, format)
    if not segments:
        raise AxiomateError("empty_document", "the document contains no text", None)
    document_id = hashlib.sha256(data).hexdigest()

    with db.transaction(conn):
        existing = conn.execute(
            "SELECT kind, language, format, published_on, attributes FROM document WHERE id = ?",
            (document_id,)).fetchone()
        if existing is not None:
            for field, value in (("kind", kind), ("language", language), ("format", format), ("published_on", published)):
                if existing[field] != value:
                    raise AxiomateError(
                        "provenance_conflict", f"this document is already stored with {field} = {existing[field]!r}", field)
            old = json.loads(existing["attributes"])
            for name in sorted(set(old) | set(stored)):
                if old.get(name) != stored.get(name):
                    raise AxiomateError(
                        "provenance_conflict",
                        f"this document is already stored with {name} = {old.get(name)!r}", f"attributes.{name}")
            count = conn.execute("SELECT count(*) FROM segment WHERE document_id = ?", (document_id,)).fetchone()[0]
            return IngestResult(document_id, count, created=False)
        conn.execute(
            "INSERT INTO document (id, kind, language, format, published_on, attributes, registry_version, original,"
            " canonical_text, extractor_version, segmenter_version) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (document_id, kind, language, format, published, canonical_json(stored), kinds.version, data, canonical,
             EXTRACTOR_VERSION, segmenter_version))
        conn.executemany(
            "INSERT INTO segment (document_id, idx, start, end, kind) VALUES (?, ?, ?, ?, ?)",
            [(document_id, index, s.start, s.end, s.kind) for index, s in enumerate(segments)])
    return IngestResult(document_id, len(segments), created=True)


def get_document(conn: sqlite3.Connection, document_id: str) -> dict:
    """Provenance, attributes, canonical text and segment count of a stored document."""
    row = conn.execute(
        "SELECT id, kind, language, format, published_on, attributes, registry_version, canonical_text,"
        " extractor_version, segmenter_version FROM document WHERE id = ?", (document_id,)).fetchone()
    if row is None:
        raise AxiomateError("not_found", f"no document with id {document_id}", "document_id")
    document = dict(row)
    document["document_id"] = document.pop("id")
    document["attributes"] = json.loads(document["attributes"])
    document["segments"] = conn.execute("SELECT count(*) FROM segment WHERE document_id = ?", (document_id,)).fetchone()[0]
    return document


def get_original(conn: sqlite3.Connection, document_id: str) -> bytes:
    """The original bytes of a stored document, exactly as ingested."""
    row = conn.execute("SELECT original FROM document WHERE id = ?", (document_id,)).fetchone()
    if row is None:
        raise AxiomateError("not_found", f"no document with id {document_id}", "document_id")
    return bytes(row["original"])


def get_segment(conn: sqlite3.Connection, document_id: str, index: int) -> dict:
    """One segment of a stored document, with its offsets and text."""
    row = conn.execute(
        "SELECT s.idx, s.start, s.end, s.kind, substr(d.canonical_text, s.start + 1, s.end - s.start) AS text"
        " FROM segment s JOIN document d ON d.id = s.document_id WHERE s.document_id = ? AND s.idx = ?",
        (document_id, index)).fetchone()
    if row is None:
        get_document(conn, document_id)
        raise AxiomateError("not_found", f"document has no segment {index}", "segment")
    return {"document_id": document_id, "index": row["idx"], "start": row["start"], "end": row["end"],
            "kind": row["kind"], "text": row["text"]}
