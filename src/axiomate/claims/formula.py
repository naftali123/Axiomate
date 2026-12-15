"""The formula model: tree, atoms, arguments, flags and assumptions (spec 001, data model: claim, atom,
argument, flag, assumption; plan decisions 9 and 10).

The checks run in the order of the data model: `parse_claim` checks shape only, `check_catalog` checks
predicates, places and values against the catalog and makes the values canonical, `check_states` checks
that unspecified and assumed arguments are covered by a flag or an assumption. Each raises an
AxiomateError naming the first offending field. `canonical` gives the claim back as JSON-ready data.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any, Union

from axiomate.claims.values import parse_value
from axiomate.errors import AxiomateError
from axiomate.registry.registry import Catalog

FLAG_REASONS = (
    "unresolved_reference", "underspecified_time", "vague_quantity", "implicit_scope", "unmapped_metric",
    "missing_background", "hedged_or_conditional", "reported_speech", "figurative", "opinion",
)
ORIGINS = ("context_store", "model", "human")
STATES = ("given", "assumed", "unspecified", "absent")
TENSES = ("past", "present", "future", "none")
OPS = ("not", "and", "or", "implies", "iff")
STATUSES = ("formal", "formal-with-assumptions", "not-formalizable")

_DOCUMENT_ID = re.compile(r"[0-9a-f]{64}")
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_PLACE_KEY = re.compile(r"[1-9][0-9]*")


@dataclass(frozen=True)
class Leaf:
    atom: int


@dataclass(frozen=True)
class Node:
    op: str
    args: tuple["Tree", ...]
    cue: tuple[int, int] | None = None


Tree = Union[Leaf, Node]


@dataclass(frozen=True)
class Argument:
    state: str
    value: Any = None
    span: tuple[int, int] | None = None


@dataclass(frozen=True)
class Atom:
    predicate: str
    tense: str
    arguments: dict[int, Argument]
    trigger: tuple[int, int] | None = None


@dataclass(frozen=True)
class Flag:
    reason: str
    resolved: bool
    atom: int | None = None
    place: int | None = None
    note: str | None = None


@dataclass(frozen=True)
class Assumption:
    statement: str
    origin: str
    atom: int | None = None
    place: int | None = None


@dataclass(frozen=True)
class Claim:
    document_id: str
    span_start: int
    span_end: int
    quote: str
    said_on: str
    tree: Tree
    atoms: tuple[Atom, ...]
    flags: tuple[Flag, ...] = ()
    assumptions: tuple[Assumption, ...] = ()
    status: str | None = None
    segment_index: int | None = None
    catalog_version: str | None = None


# --- shape ---------------------------------------------------------------------

def _bad(field_: str, message: str) -> AxiomateError:
    return AxiomateError("schema_invalid", message, field_)


def _object(data: Any, where: str, required: tuple[str, ...], optional: tuple[str, ...] = ()) -> dict:
    """An object with only the allowed keys and all the required ones."""
    prefix = f"{where}." if where else ""
    if not isinstance(data, dict):
        raise _bad(where or "claim", "must be an object")
    for key in data:
        if key not in required and key not in optional:
            raise _bad(prefix + str(key), "unknown field")
    for key in required:
        if key not in data:
            raise _bad(prefix + key, "is required")
    return data


def _int(value: Any, where: str, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise _bad(where, f"must be a whole number of at least {minimum}")
    return value


def _text(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value:
        raise _bad(where, "must be non-empty text")
    return value


def _choice(value: Any, allowed: tuple[str, ...], where: str) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise _bad(where, f"must be one of {', '.join(allowed)}")
    return value


def _span(value: Any, where: str) -> tuple[int, int]:
    if (not isinstance(value, (list, tuple)) or len(value) != 2
            or any(isinstance(x, bool) or not isinstance(x, int) for x in value)
            or not 0 <= value[0] < value[1]):
        raise _bad(where, "must be a span [start, end] of whole numbers with 0 <= start < end")
    return value[0], value[1]


def _tree(data: Any, where: str, atom_count: int, used: list[int]) -> Tree:
    if not isinstance(data, dict):
        raise _bad(where, "must be an atom leaf or an operator node")
    if "atom" in data:
        _object(data, where, ("atom",))
        index = data["atom"]
        if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < atom_count:
            raise _bad(f"{where}.atom", "must be the index of an atom")
        used.append(index)
        return Leaf(index)
    data = _object(data, where, ("op", "args"), ("cue",))
    op = _choice(data["op"], OPS, f"{where}.op")
    raw = data["args"]
    if not isinstance(raw, list):
        raise _bad(f"{where}.args", "must be a list")
    count = len(raw)
    if (op == "not" and count != 1) or (op in ("and", "or") and count < 2) or (op in ("implies", "iff") and count != 2):
        needs = {"not": "one argument", "and": "two or more arguments", "or": "two or more arguments"}
        raise _bad(f"{where}.args", f"{op} takes {needs.get(op, 'exactly two arguments')}")
    cue = _span(data["cue"], f"{where}.cue") if "cue" in data else None
    args = tuple(_tree(arg, f"{where}.args[{i}]", atom_count, used) for i, arg in enumerate(raw))
    return Node(op, args, cue)


def _argument(data: Any, where: str) -> Argument:
    data = _object(data, where, ("state",), ("value", "span"))
    state = _choice(data["state"], STATES, f"{where}.state")
    if state in ("given", "assumed"):
        if data.get("value") is None:
            raise _bad(f"{where}.value", f"a {state} place needs a value")
    else:
        if "value" in data:
            raise _bad(f"{where}.value", f"an {state} place carries no value")
        if "span" in data:
            raise _bad(f"{where}.span", f"an {state} place carries no span")
    span = _span(data["span"], f"{where}.span") if "span" in data else None
    return Argument(state, copy.deepcopy(data.get("value")), span)


def _atom(data: Any, where: str) -> Atom:
    data = _object(data, where, ("predicate", "tense", "arguments"), ("trigger",))
    predicate = _text(data["predicate"], f"{where}.predicate")
    tense = _choice(data["tense"], TENSES, f"{where}.tense")
    trigger = _span(data["trigger"], f"{where}.trigger") if "trigger" in data else None
    raw = data["arguments"]
    if not isinstance(raw, dict):
        raise _bad(f"{where}.arguments", "must be an object keyed by place number")
    arguments: dict[int, Argument] = {}
    for key, argument in raw.items():
        if not isinstance(key, str) or not _PLACE_KEY.fullmatch(key):
            raise _bad(f"{where}.arguments.{key}", "keys are place numbers 1, 2, 3 ...")
        arguments[int(key)] = _argument(argument, f"{where}.arguments.{key}")
    return Atom(predicate, tense, arguments, trigger)


def _target(data: dict, where: str, atom_count: int) -> tuple[int | None, int | None]:
    """The optional atom and place a flag or assumption concerns."""
    atom = place = None
    if "atom" in data:
        atom = _int(data["atom"], f"{where}.atom")
        if atom >= atom_count:
            raise _bad(f"{where}.atom", "must be the index of an atom")
    if "place" in data:
        place = _int(data["place"], f"{where}.place", 1)
        if atom is None:
            raise _bad(f"{where}.place", "a place needs the atom it belongs to")
    return atom, place


def _flag(data: Any, where: str, atom_count: int) -> Flag:
    data = _object(data, where, ("reason", "resolved"), ("atom", "place", "note"))
    reason = _choice(data["reason"], FLAG_REASONS, f"{where}.reason")
    if not isinstance(data["resolved"], bool):
        raise _bad(f"{where}.resolved", "must be true or false")
    atom, place = _target(data, where, atom_count)
    note = _text(data["note"], f"{where}.note") if "note" in data else None
    return Flag(reason, data["resolved"], atom, place, note)


def _assumption(data: Any, where: str, atom_count: int) -> Assumption:
    data = _object(data, where, ("statement", "origin"), ("atom", "place"))
    statement = _text(data["statement"], f"{where}.statement")
    origin = _choice(data["origin"], ORIGINS, f"{where}.origin")
    return Assumption(statement, origin, *_target(data, where, atom_count))


def _list(data: dict, key: str) -> list:
    value = data.get(key, [])
    if not isinstance(value, list):
        raise _bad(key, "must be a list")
    return value


def parse_claim(data: Any) -> Claim:
    """The claim from submitted data; shape only, nothing is checked against the catalog."""
    data = _object(data, "", ("document_id", "span_start", "span_end", "quote", "said_on", "tree", "atoms"),
                   ("flags", "assumptions", "status", "segment_index", "catalog_version"))
    if not isinstance(data["document_id"], str) or not _DOCUMENT_ID.fullmatch(data["document_id"]):
        raise _bad("document_id", "must be 64 lowercase hexadecimal characters")
    span_start = _int(data["span_start"], "span_start")
    span_end = _int(data["span_end"], "span_end")
    if span_end <= span_start:
        raise _bad("span_end", "must be greater than span_start")
    quote = _text(data["quote"], "quote")
    said_on = data["said_on"]
    if not isinstance(said_on, str) or not _ISO_DATE.fullmatch(said_on):
        raise _bad("said_on", "must be a date written YYYY-MM-DD")
    try:
        date.fromisoformat(said_on)
    except ValueError:
        raise _bad("said_on", "must be a real date") from None
    raw_atoms = data["atoms"]
    if not isinstance(raw_atoms, list) or not raw_atoms:
        raise _bad("atoms", "must be a non-empty list")
    atoms = tuple(_atom(raw, f"atoms[{i}]") for i, raw in enumerate(raw_atoms))
    used: list[int] = []
    tree = _tree(data["tree"], "tree", len(atoms), used)
    if sorted(used) != list(range(len(atoms))):
        raise _bad("tree", "every atom must appear in the tree exactly once")
    flags = tuple(_flag(raw, f"flags[{i}]", len(atoms)) for i, raw in enumerate(_list(data, "flags")))
    assumptions = tuple(_assumption(raw, f"assumptions[{i}]", len(atoms))
                        for i, raw in enumerate(_list(data, "assumptions")))
    status = _choice(data["status"], STATUSES, "status") if "status" in data else None
    segment_index = _int(data["segment_index"], "segment_index") if "segment_index" in data else None
    catalog_version = _text(data["catalog_version"], "catalog_version") if "catalog_version" in data else None
    return Claim(data["document_id"], span_start, span_end, quote, said_on, tree, atoms, flags, assumptions,
                 status, segment_index, catalog_version)


# --- catalog -------------------------------------------------------------------

def check_catalog(claim: Claim, catalog: Catalog) -> Claim:
    """Predicates, places and values against the catalog; returns the claim with canonical values."""
    atoms = []
    for i, atom in enumerate(claim.atoms):
        where = f"atoms[{i}]"
        predicate = catalog.predicates.get(atom.predicate)
        if predicate is None:
            raise AxiomateError("unknown_predicate", f"{atom.predicate!r} is not in the catalog",
                                f"{where}.predicate")
        for number in sorted(atom.arguments):
            if number not in predicate.places:
                raise AxiomateError("unknown_place", f"{atom.predicate} has no place {number}",
                                    f"{where}.arguments.{number}")
        for number in predicate.places:
            if number not in atom.arguments:
                raise AxiomateError("missing_place", f"place {number} of {atom.predicate} needs an argument",
                                    f"{where}.arguments.{number}")
        arguments = {}
        for number, place in predicate.places.items():
            argument = atom.arguments[number]
            if argument.state == "absent" and place.required:
                raise AxiomateError("absent_required_place", f"place {number} ({place.role}) is required",
                                    f"{where}.arguments.{number}")
            if argument.value is not None:
                try:
                    argument = replace(argument, value=parse_value(place, argument.value))
                except ValueError as error:
                    raise AxiomateError("invalid_value", f"place {number} ({place.role}): {error}",
                                        f"{where}.arguments.{number}.value") from None
            arguments[number] = argument
        atoms.append(replace(atom, arguments=arguments))
    for kind, items in (("flags", claim.flags), ("assumptions", claim.assumptions)):
        for j, item in enumerate(items):
            if item.place is not None and item.place not in catalog.predicates[atoms[item.atom].predicate].places:
                raise AxiomateError("unknown_place", f"{atoms[item.atom].predicate} has no place {item.place}",
                                    f"{kind}[{j}].place")
    return replace(claim, atoms=tuple(atoms))


# --- argument states -----------------------------------------------------------

def check_states(claim: Claim, catalog: Catalog) -> Claim:
    """Unspecified required places are covered by an unresolved flag, assumed places by an assumption."""
    flagged = {(f.atom, f.place) for f in claim.flags if not f.resolved}
    assumed = {(a.atom, a.place) for a in claim.assumptions}
    for i, atom in enumerate(claim.atoms):
        places = catalog.predicates[atom.predicate].places
        for number, argument in atom.arguments.items():
            where = f"atoms[{i}].arguments.{number}"
            if argument.state == "unspecified" and places[number].required and (i, number) not in flagged:
                raise AxiomateError("unspecified_without_flag",
                                    f"required place {number} is unspecified and no unresolved flag names it", where)
            if argument.state == "assumed" and (i, number) not in assumed:
                raise AxiomateError("assumed_without_assumption",
                                    f"place {number} is assumed and no assumption names it", where)
    return claim


# --- canonical form --------------------------------------------------------------

def _tree_data(tree: Tree) -> dict:
    if isinstance(tree, Leaf):
        return {"atom": tree.atom}
    data: dict[str, Any] = {"op": tree.op, "args": [_tree_data(arg) for arg in tree.args]}
    if tree.cue is not None:
        data["cue"] = list(tree.cue)
    return data


def _argument_data(argument: Argument) -> dict:
    data: dict[str, Any] = {"state": argument.state}
    if argument.value is not None:
        data["value"] = copy.deepcopy(argument.value)
    if argument.span is not None:
        data["span"] = list(argument.span)
    return data


def _atom_data(atom: Atom) -> dict:
    data: dict[str, Any] = {
        "predicate": atom.predicate, "tense": atom.tense,
        "arguments": {str(n): _argument_data(a) for n, a in sorted(atom.arguments.items())}}
    if atom.trigger is not None:
        data["trigger"] = list(atom.trigger)
    return data


def _target_data(item: Flag | Assumption, data: dict) -> dict:
    if item.atom is not None:
        data["atom"] = item.atom
    if item.place is not None:
        data["place"] = item.place
    return data


def canonical(claim: Claim) -> dict:
    """The claim as JSON-ready data; what was not given is left out, flags and assumptions are always lists."""
    data: dict[str, Any] = {
        "document_id": claim.document_id, "span_start": claim.span_start, "span_end": claim.span_end,
        "quote": claim.quote, "said_on": claim.said_on, "tree": _tree_data(claim.tree),
        "atoms": [_atom_data(a) for a in claim.atoms],
        "flags": [_target_data(f, {"reason": f.reason, "resolved": f.resolved, **({"note": f.note} if f.note else {})})
                  for f in claim.flags],
        "assumptions": [_target_data(a, {"statement": a.statement, "origin": a.origin}) for a in claim.assumptions]}
    for key in ("status", "segment_index", "catalog_version"):
        if getattr(claim, key) is not None:
            data[key] = getattr(claim, key)
    return data


def predicates(claim: Claim) -> list[str]:
    """The distinct predicate ids of the claim, sorted."""
    return sorted({atom.predicate for atom in claim.atoms})
