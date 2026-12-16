"""The kind registry and the predicate catalog: versioned files, parsed once and refused if malformed.

`parse_kinds` and `parse_catalog` take the decoded JSON and return frozen objects, or raise a
RegistryError naming what is wrong. Unknown keys are refused at every level. `load_kinds` and
`load_catalog` read the two files shipped in this package (spec 001, data model: registries).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import cache
from importlib import resources
from typing import Any

PLACE_TYPES = ("entity", "amount", "period", "enum", "text")
UNITS = ("currency", "currency_per_share", "percent")
ATTRIBUTE_TYPES = ("string", "integer", "date", "enum")
FORMATS = ("text", "html")
TENSES = ("past", "present", "future", "none")


class RegistryError(ValueError):
    """A registry file that does not follow the rules."""


@dataclass(frozen=True)
class Attribute:
    name: str
    type: str
    required: bool
    values: tuple[str, ...] | None = None
    pattern: str | None = None
    zero_pad: int | None = None
    min: int | None = None
    max: int | None = None


@dataclass(frozen=True)
class Kind:
    kind: str
    languages: tuple[str, ...]
    formats: tuple[str, ...]
    attributes: dict[str, Attribute] = field(default_factory=dict)


@dataclass(frozen=True)
class Kinds:
    version: str
    kinds: dict[str, Kind]


@dataclass(frozen=True)
class Place:
    place: int
    role: str
    type: str
    required: bool
    units: tuple[str, ...] | None = None
    values: tuple[str, ...] | None = None
    schemes: tuple[str, ...] | None = None


@dataclass(frozen=True)
class Trigger:
    form: str
    tense: str


@dataclass(frozen=True)
class Predicate:
    id: str
    domain: str
    glosses: dict[str, str]
    places: dict[int, Place]
    triggers: tuple[Trigger, ...] = ()


@dataclass(frozen=True)
class Catalog:
    version: str
    predicates: dict[str, Predicate]


# --- helpers -----------------------------------------------------------------

def _object(data: Any, where: str, required: tuple[str, ...], optional: tuple[str, ...] = ()) -> dict:
    if not isinstance(data, dict):
        raise RegistryError(f"{where}: must be an object")
    for key in data:
        if key not in required and key not in optional:
            raise RegistryError(f"{where}: unknown key {key!r}")
    for key in required:
        if key not in data:
            raise RegistryError(f"{where}: missing key {key!r}")
    return data


def _text(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value:
        raise RegistryError(f"{where}: must be a non-empty string")
    return value


def _bool(value: Any, where: str) -> bool:
    if not isinstance(value, bool):
        raise RegistryError(f"{where}: must be true or false")
    return value


def _int(value: Any, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise RegistryError(f"{where}: must be an integer")
    return value


def _list(value: Any, where: str) -> list:
    if not isinstance(value, list):
        raise RegistryError(f"{where}: must be a list")
    return value


def _strings(value: Any, where: str, allowed: tuple[str, ...] | None = None) -> tuple[str, ...]:
    items = _list(value, where)
    if not items:
        raise RegistryError(f"{where}: must not be empty")
    result = tuple(_text(item, f"{where}[{i}]") for i, item in enumerate(items))
    if len(set(result)) != len(result):
        raise RegistryError(f"{where}: repeats an entry")
    if allowed is not None and not set(result) <= set(allowed):
        raise RegistryError(f"{where}: each entry must be one of {', '.join(allowed)}")
    return result


def _only_for(data: dict, key: str, applies: bool, where: str, kind: str) -> Any:
    """A key that must be present for one type and absent for all others."""
    if applies and key not in data:
        raise RegistryError(f"{where}: {key!r} is required for {kind}")
    if not applies and key in data:
        raise RegistryError(f"{where}: {key!r} only applies to {kind}")
    return data.get(key)


def _version(data: dict, where: str) -> str:
    return _text(data["version"], f"{where}.version")


# --- kinds -------------------------------------------------------------------

def _attribute(data: Any, where: str) -> Attribute:
    data = _object(data, where, ("name", "type", "required"),
                   ("values", "pattern", "zero_pad", "min", "max"))
    name = _text(data["name"], f"{where}.name")
    kind = data["type"]
    if kind not in ATTRIBUTE_TYPES:
        raise RegistryError(f"{where}.type: must be one of {', '.join(ATTRIBUTE_TYPES)}")
    values = _only_for(data, "values", kind == "enum", where, "enum attributes")
    if "pattern" in data or "zero_pad" in data:
        if kind != "string":
            raise RegistryError(f"{where}: 'pattern' and 'zero_pad' only apply to string attributes")
    if "min" in data or "max" in data:
        if kind != "integer":
            raise RegistryError(f"{where}: 'min' and 'max' only apply to integer attributes")
    return Attribute(
        name=name, type=kind, required=_bool(data["required"], f"{where}.required"),
        values=_strings(values, f"{where}.values") if values is not None else None,
        pattern=_text(data["pattern"], f"{where}.pattern") if "pattern" in data else None,
        zero_pad=_int(data["zero_pad"], f"{where}.zero_pad") if "zero_pad" in data else None,
        min=_int(data["min"], f"{where}.min") if "min" in data else None,
        max=_int(data["max"], f"{where}.max") if "max" in data else None)


def _kind(data: Any, where: str) -> Kind:
    data = _object(data, where, ("kind", "languages", "formats", "attributes"))
    attributes: dict[str, Attribute] = {}
    for i, raw in enumerate(_list(data["attributes"], f"{where}.attributes")):
        attribute = _attribute(raw, f"{where}.attributes[{i}]")
        if attribute.name in attributes:
            raise RegistryError(f"{where}.attributes[{i}]: duplicate attribute {attribute.name!r}")
        attributes[attribute.name] = attribute
    return Kind(kind=_text(data["kind"], f"{where}.kind"),
                languages=_strings(data["languages"], f"{where}.languages"),
                formats=_strings(data["formats"], f"{where}.formats", FORMATS),
                attributes=attributes)


def parse_kinds(data: Any) -> Kinds:
    data = _object(data, "kinds", ("version", "kinds"))
    kinds: dict[str, Kind] = {}
    for i, raw in enumerate(_list(data["kinds"], "kinds.kinds")):
        kind = _kind(raw, f"kinds.kinds[{i}]")
        if kind.kind in kinds:
            raise RegistryError(f"kinds.kinds[{i}]: duplicate kind {kind.kind!r}")
        kinds[kind.kind] = kind
    return Kinds(version=_version(data, "kinds"), kinds=kinds)


# --- catalog -----------------------------------------------------------------

def _place(data: Any, where: str, number: int) -> Place:
    data = _object(data, where, ("place", "role", "type", "required"), ("units", "values", "schemes"))
    if _int(data["place"], f"{where}.place") != number:
        raise RegistryError(f"{where}.place: places are numbered 1, 2, 3 ... in order; expected {number}")
    kind = data["type"]
    if kind not in PLACE_TYPES:
        raise RegistryError(f"{where}.type: must be one of {', '.join(PLACE_TYPES)}")
    units = _only_for(data, "units", kind == "amount", where, "amount places")
    values = _only_for(data, "values", kind == "enum", where, "enum places")
    schemes = _only_for(data, "schemes", kind == "entity", where, "entity places")
    return Place(
        place=number, role=_text(data["role"], f"{where}.role"), type=kind,
        required=_bool(data["required"], f"{where}.required"),
        units=_strings(units, f"{where}.units", UNITS) if units is not None else None,
        values=_strings(values, f"{where}.values") if values is not None else None,
        schemes=_strings(schemes, f"{where}.schemes") if schemes is not None else None)


def _trigger(data: Any, where: str) -> Trigger:
    data = _object(data, where, ("form", "tense"))
    if data["tense"] not in TENSES:
        raise RegistryError(f"{where}.tense: must be one of {', '.join(TENSES)}")
    return Trigger(form=_text(data["form"], f"{where}.form"), tense=data["tense"])


def _predicate(data: Any, where: str) -> Predicate:
    data = _object(data, where, ("id", "domain", "glosses", "places"), ("triggers",))
    glosses = data["glosses"]
    if not isinstance(glosses, dict) or not glosses:
        raise RegistryError(f"{where}.glosses: must be a non-empty object")
    for language, gloss in glosses.items():
        _text(language, f"{where}.glosses")
        _text(gloss, f"{where}.glosses.{language}")
    raw_places = _list(data["places"], f"{where}.places")
    if not raw_places:
        raise RegistryError(f"{where}.places: must not be empty")
    places = {n: _place(raw, f"{where}.places[{n - 1}]", n) for n, raw in enumerate(raw_places, start=1)}
    triggers = tuple(_trigger(raw, f"{where}.triggers[{i}]")
                     for i, raw in enumerate(_list(data.get("triggers", []), f"{where}.triggers")))
    return Predicate(id=_text(data["id"], f"{where}.id"), domain=_text(data["domain"], f"{where}.domain"),
                     glosses=dict(glosses), places=places, triggers=triggers)


def parse_catalog(data: Any) -> Catalog:
    data = _object(data, "catalog", ("version", "predicates"))
    predicates: dict[str, Predicate] = {}
    for i, raw in enumerate(_list(data["predicates"], "catalog.predicates")):
        predicate = _predicate(raw, f"catalog.predicates[{i}]")
        if predicate.id in predicates:
            raise RegistryError(f"catalog.predicates[{i}]: duplicate predicate {predicate.id!r}")
        predicates[predicate.id] = predicate
    return Catalog(version=_version(data, "catalog"), predicates=predicates)


# --- the shipped files -------------------------------------------------------

def _read(name: str) -> Any:
    return json.loads(resources.files("axiomate.registry").joinpath(name).read_text(encoding="utf-8"))


@cache
def load_kinds() -> Kinds:
    return parse_kinds(_read("kinds.json"))


@cache
def load_catalog() -> Catalog:
    return parse_catalog(_read("catalog.json"))
