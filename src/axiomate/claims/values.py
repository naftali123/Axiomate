"""The five value types (spec 001, data model: value types; plan decision 8).

`parse_value(place, value)` checks one value against the type and constraints of a catalog place and
returns it in canonical form, or raises ValueError. Decimals are text in one plain form, never floats.
"""
from __future__ import annotations

import json
import re
from datetime import date
from decimal import Decimal
from typing import Any

from axiomate.registry.registry import Place

PRECISIONS = ("exact", "approximate", "at_least", "at_most", "range")
SCALES = ("units", "thousands", "millions", "billions")
PERIOD_KINDS = ("duration", "instant")
FISCAL_PERIODS = ("Q1", "Q2", "Q3", "Q4", "H1", "9M", "FY")
FISCAL_YEARS = (1900, 2100)

_NUMBER = re.compile(r"-?(?:\d+(?:\.\d+)?|\.\d+)")
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_CURRENCY = re.compile(r"[A-Z]{3}")
_CIK_MAX = 10


def plain_decimal(value: Any) -> str:
    """An exact decimal in one plain form; floats and other notations are refused."""
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("must be a finite decimal number")
        text = format(value, "f")
    elif isinstance(value, int) and not isinstance(value, bool):
        text = str(value)
    elif isinstance(value, str) and _NUMBER.fullmatch(value):
        text = format(Decimal(value), "f")
    else:
        raise ValueError("must be a plain decimal number given as text or a whole number, not a float")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def canonical_json(obj: Any) -> str:
    """Keys sorted, no whitespace, text not escaped."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _keys(value: Any, keys: tuple[str, ...], what: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{what} must be an object")
    if set(value) != set(keys):
        raise ValueError(f"{what} must have exactly the keys {', '.join(keys)}")
    return value


def _choice(value: Any, allowed: tuple[str, ...], what: str) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise ValueError(f"{what} must be one of {', '.join(allowed)}")
    return value


def _span(value: Any) -> list[int]:
    if (not isinstance(value, (list, tuple)) or len(value) != 2
            or any(isinstance(x, bool) or not isinstance(x, int) for x in value)):
        raise ValueError("span must be two whole numbers [start, end]")
    start, end = value
    if not 0 <= start < end:
        raise ValueError("span must satisfy 0 <= start < end")
    return [start, end]


def _day(value: Any, what: str) -> str:
    if not isinstance(value, str) or not _ISO_DATE.fullmatch(value):
        raise ValueError(f"{what} must be a date written YYYY-MM-DD")
    date.fromisoformat(value)
    return value


def _entity(place: Place, value: Any) -> dict:
    if isinstance(value, dict) and "span" in value:
        return {"span": _span(_keys(value, ("span",), "entity")["span"])}
    value = _keys(value, ("scheme", "id"), "entity")
    scheme, ident = value["scheme"], value["id"]
    if scheme not in (place.schemes or ()):
        raise ValueError(f"scheme must be one of {', '.join(place.schemes or ())}")
    if not isinstance(ident, str) or not ident:
        raise ValueError("entity id must be non-empty text")
    if scheme == "cik":
        if not (ident.isascii() and ident.isdigit() and len(ident) <= _CIK_MAX):
            raise ValueError("a cik is up to ten digits")
        ident = ident.zfill(_CIK_MAX)
    return {"scheme": scheme, "id": ident}


def _amount(place: Place, value: Any) -> dict:
    value = _keys(value, ("precision", "low", "high", "stated", "scale", "unit", "currency"), "amount")
    precision = _choice(value["precision"], PRECISIONS, "precision")
    low, high, stated = (plain_decimal(value[k]) for k in ("low", "high", "stated"))
    if Decimal(stated) < 0:
        raise ValueError("stated is the figure as written, without a sign; the sign is in low and high")
    if Decimal(low) > Decimal(high):
        raise ValueError("low must not exceed high")
    if precision != "range" and Decimal(low) != Decimal(high):
        raise ValueError("low and high differ only for a range")
    unit = _choice(value["unit"], place.units or (), "unit")
    currency = value["currency"]
    if unit == "percent":
        if currency is not None:
            raise ValueError("a percent has no currency")
    elif not isinstance(currency, str) or not _CURRENCY.fullmatch(currency):
        raise ValueError("currency must be an ISO 4217 code such as USD")
    return {"precision": precision, "low": low, "high": high, "stated": stated,
            "scale": _choice(value["scale"], SCALES, "scale"), "unit": unit, "currency": currency}


def _period(place: Place, value: Any) -> dict:
    value = _keys(value, ("kind", "fiscal_year", "fiscal_period", "start", "end"), "period")
    kind = _choice(value["kind"], PERIOD_KINDS, "kind")
    year, label = value["fiscal_year"], value["fiscal_period"]
    if year is not None and (isinstance(year, bool) or not isinstance(year, int)
                             or not FISCAL_YEARS[0] <= year <= FISCAL_YEARS[1]):
        raise ValueError(f"fiscal_year must be null or a whole year from {FISCAL_YEARS[0]} to {FISCAL_YEARS[1]}")
    if label is not None:
        _choice(label, FISCAL_PERIODS, "fiscal_period")
        if year is None:
            raise ValueError("a fiscal_period needs a fiscal_year")
    start, end = _day(value["start"], "start"), _day(value["end"], "end")
    if start > end:
        raise ValueError("start must not be after end")
    if kind == "instant" and start != end:
        raise ValueError("an instant has one date: start equals end")
    return {"kind": kind, "fiscal_year": year, "fiscal_period": label, "start": start, "end": end}


def _enum(place: Place, value: Any) -> str:
    return _choice(value, place.values or (), "value")


def _text(place: Place, value: Any) -> dict:
    return {"span": _span(_keys(value, ("span",), "text")["span"])}


_PARSERS = {"entity": _entity, "amount": _amount, "period": _period, "enum": _enum, "text": _text}


def parse_value(place: Place, value: Any) -> Any:
    """The canonical value for this place, or ValueError."""
    return _PARSERS[place.type](place, value)
