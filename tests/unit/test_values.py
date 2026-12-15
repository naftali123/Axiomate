"""The five value types (spec 001, data model: value types; plan decision 8)."""
from __future__ import annotations

from decimal import Decimal

import pytest

from axiomate.claims.values import canonical_json, parse_value, plain_decimal
from axiomate.registry.registry import load_catalog, parse_catalog

_REVENUE = load_catalog().predicates["revenue"].places
_EPS = load_catalog().predicates["earnings_per_share"].places
_FIGURE = load_catalog().predicates["financial_figure"].places
_GENERAL = parse_catalog({"version": "t", "predicates": [{
    "id": "meet", "domain": "general", "glosses": {"en": "x1 meets x2"},
    "places": [
        {"place": 1, "role": "a", "type": "entity", "required": True, "schemes": ["name", "cik"]},
        {"place": 2, "role": "b", "type": "entity", "required": True, "schemes": ["name"]},
    ]}]}).predicates["meet"].places

COMPANY, PERIOD, AMOUNT, BASIS = _REVENUE[1], _REVENUE[2], _REVENUE[3], _REVENUE[4]


def _amount(**change):
    value = {"precision": "exact", "low": "-1800000", "high": "-1800000", "stated": "1.8", "scale": "millions",
             "unit": "currency", "currency": "USD"}
    value.update(change)
    return value


def _period(**change):
    value = {"kind": "duration", "fiscal_year": 2021, "fiscal_period": "H1", "start": "2021-01-01",
             "end": "2021-06-30"}
    value.update(change)
    return value


# --- decimals and canonical JSON --------------------------------------------

@pytest.mark.parametrize("given, plain", [
    ("1.80", "1.8"), (".71", "0.71"), ("-.5", "-0.5"), ("1800000", "1800000"), ("1.000", "1"), ("-0", "0"),
    ("0.0", "0"), (1800000, "1800000"), (Decimal("2.50"), "2.5"), (Decimal("1E+3"), "1000"), ("-0.00", "0"),
])
def test_decimals_have_one_plain_form(given, plain):
    assert plain_decimal(given) == plain


@pytest.mark.parametrize("bad", [1.8, True, "1,800", "1e3", "", " 1", "abc", None, "1.", "--1"])
def test_decimals_refuse_floats_and_other_forms(bad):
    with pytest.raises(ValueError):
        plain_decimal(bad)


def test_canonical_json_sorts_keys_and_drops_whitespace():
    assert canonical_json({"b": 1, "a": [1, {"d": "א", "c": None}]}) == '{"a":[1,{"c":null,"d":"א"}],"b":1}'


# --- entity ------------------------------------------------------------------

def test_company_key_is_zero_padded():
    assert parse_value(COMPANY, {"scheme": "cik", "id": "1318568"}) == {"scheme": "cik", "id": "0001318568"}
    assert parse_value(COMPANY, {"scheme": "cik", "id": "0001318568"}) == {"scheme": "cik", "id": "0001318568"}


@pytest.mark.parametrize("bad", [
    {"scheme": "lei", "id": "1"},                       # scheme not allowed at this place
    {"scheme": "cik", "id": "12345678901"},             # too long
    {"scheme": "cik", "id": "12a"},
    {"scheme": "cik", "id": 1318568},
    {"scheme": "cik"},
    {"scheme": "cik", "id": "1", "name": "x"},
    "0001318568",
])
def test_bad_company_keys_are_refused(bad):
    with pytest.raises(ValueError):
        parse_value(COMPANY, bad)


def test_entity_may_be_a_span():
    assert parse_value(_GENERAL[2], {"span": [3, 9]}) == {"span": [3, 9]}
    assert parse_value(_GENERAL[2], {"scheme": "name", "id": "Dana"}) == {"scheme": "name", "id": "Dana"}


@pytest.mark.parametrize("bad", [{"span": [9, 3]}, {"span": [3, 3]}, {"span": [-1, 3]}, {"span": [3]},
                                 {"span": ["3", 9]}, {"span": [3, 9], "scheme": "name"},
                                 {"scheme": "name", "id": ""}])
def test_bad_entities_are_refused(bad):
    with pytest.raises(ValueError):
        parse_value(_GENERAL[2], bad)


# --- amount ------------------------------------------------------------------

def test_amount_is_canonical():
    value = parse_value(AMOUNT, _amount(low="-1800000.0", high=Decimal("-1800000"), stated="1.80"))
    assert value == _amount()


def test_percent_has_no_currency():
    value = _amount(unit="percent", currency=None, low="12.5", high="12.5", stated="12.5", scale="units")
    assert parse_value(AMOUNT, value)["currency"] is None
    with pytest.raises(ValueError):
        parse_value(AMOUNT, {**value, "currency": "USD"})


def test_range_allows_low_below_high():
    value = parse_value(AMOUNT, _amount(precision="range", low="1000000", high="2000000"))
    assert (value["low"], value["high"]) == ("1000000", "2000000")


@pytest.mark.parametrize("change", [
    {"low": "2", "high": "1"},                                 # low above high
    {"low": "1", "high": "2"},                                 # unequal but not a range
    {"precision": "roughly"},
    {"scale": "dozens"},
    {"unit": "currency_per_share"},                            # not a unit of this place
    {"currency": None},                                        # currency missing for a currency unit
    {"currency": "usd"},
    {"currency": "US"},
    {"low": 1.5, "high": 1.5},                                 # floats are inexact
    {"stated": "one"},
    {"stated": "-1.8"},                                        # the sign belongs to low and high
    {"extra": 1},
])
def test_bad_amounts_are_refused(change):
    with pytest.raises(ValueError):
        parse_value(AMOUNT, _amount(**change))


def test_amount_keys_are_all_required():
    for key in ("precision", "low", "high", "stated", "scale", "unit", "currency"):
        value = _amount()
        del value[key]
        with pytest.raises(ValueError):
            parse_value(AMOUNT, value)


def test_amount_units_come_from_the_place():
    eps = _amount(low="0.71", high="0.71", stated="0.71", scale="units", unit="currency_per_share")
    assert parse_value(_EPS[3], eps)["unit"] == "currency_per_share"
    with pytest.raises(ValueError):
        parse_value(AMOUNT, eps)
    with pytest.raises(ValueError):
        parse_value(_EPS[3], _amount())
    assert parse_value(_FIGURE[3], eps)["unit"] == "currency_per_share"


# --- period ------------------------------------------------------------------

def test_period_is_canonical():
    assert parse_value(PERIOD, _period()) == _period()


def test_period_may_lack_fiscal_labels():
    value = _period(fiscal_year=None, fiscal_period=None)
    assert parse_value(PERIOD, value) == value


def test_instant_has_one_date():
    value = _period(kind="instant", fiscal_period=None, start="2021-06-30", end="2021-06-30")
    assert parse_value(PERIOD, value) == value
    with pytest.raises(ValueError):
        parse_value(PERIOD, {**value, "start": "2021-01-01"})


@pytest.mark.parametrize("change", [
    {"start": "2021-07-01"},                                   # start after end
    {"end": "2021-02-30"},                                     # not a date
    {"end": "2021/06/30"},
    {"kind": "moment"},
    {"fiscal_period": "Q5"},
    {"fiscal_year": 1800},
    {"fiscal_year": "2021"},
    {"fiscal_year": True},
    {"fiscal_year": None},                                     # a fiscal period needs its year
    {"start": None},
    {"extra": 1},
])
def test_bad_periods_are_refused(change):
    with pytest.raises(ValueError):
        parse_value(PERIOD, _period(**change))


def test_period_keys_are_all_required():
    for key in ("kind", "fiscal_year", "fiscal_period", "start", "end"):
        value = _period()
        del value[key]
        with pytest.raises(ValueError):
            parse_value(PERIOD, value)


# --- enum and text -----------------------------------------------------------

def test_enum_takes_one_of_the_place_values():
    assert parse_value(BASIS, "adjusted") == "adjusted"
    for bad in ("Adjusted", "actual", 1, None, ["reported"]):
        with pytest.raises(ValueError):
            parse_value(BASIS, bad)


def test_text_is_a_span():
    assert parse_value(_FIGURE[7], {"span": [0, 14]}) == {"span": [0, 14]}
    for bad in ({"span": [5, 5]}, {"span": [5, 2]}, "rental revenue", {"span": [0, 14], "text": "x"}, {}):
        with pytest.raises(ValueError):
            parse_value(_FIGURE[7], bad)
