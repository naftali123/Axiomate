"""The kind registry and the predicate catalog (spec 001, data model: registries; plan decisions 2, 7)."""
from __future__ import annotations

import copy

import pytest

from axiomate.registry.registry import RegistryError, load_catalog, load_kinds, parse_catalog, parse_kinds


# --- the shipped files -------------------------------------------------------

def test_kinds_file_loads_with_its_version():
    kinds = load_kinds()
    assert kinds.version == "2"
    assert list(kinds.kinds) == ["filing", "wikipedia", "constructed"]
    filing = kinds.kinds["filing"]
    assert filing.languages == ("en",)
    assert filing.formats == ("text", "html")
    assert list(filing.attributes) == ["publisher_cik", "document_type", "fiscal_year", "fiscal_period"]
    assert filing.attributes["publisher_cik"].required is True
    assert filing.attributes["publisher_cik"].zero_pad == 10
    assert filing.attributes["fiscal_year"].required is False
    assert filing.attributes["fiscal_year"].min == 1900 and filing.attributes["fiscal_year"].max == 2100
    assert "9M" in filing.attributes["fiscal_period"].values


def test_catalog_file_loads_with_its_version():
    catalog = load_catalog()
    assert catalog.version == "1"
    assert set(catalog.predicates) == {
        "revenue", "net_income", "earnings_per_share", "operating_cash_flow", "financial_figure"}


@pytest.mark.parametrize("predicate", ["revenue", "net_income", "earnings_per_share", "operating_cash_flow"])
def test_financial_predicates_share_six_places(predicate):
    places = load_catalog().predicates[predicate].places
    assert list(places) == [1, 2, 3, 4, 5, 6]
    assert [(p.role, p.type, p.required) for p in places.values()] == [
        ("company", "entity", True), ("period", "period", True), ("amount", "amount", True),
        ("basis", "enum", True), ("nature", "enum", True), ("baseline", "period", False)]
    assert places[1].schemes == ("cik",)
    assert places[4].values == ("reported", "adjusted")
    assert places[5].values == ("actual", "guidance", "forecast")
    assert "percent" in places[3].units


def test_amount_units_follow_the_metric():
    predicates = load_catalog().predicates
    assert predicates["earnings_per_share"].places[3].units == ("currency_per_share", "percent")
    for name in ("revenue", "net_income", "operating_cash_flow"):
        assert predicates[name].places[3].units == ("currency", "percent")


def test_financial_figure_adds_a_label():
    places = load_catalog().predicates["financial_figure"].places
    assert list(places) == [1, 2, 3, 4, 5, 6, 7]
    assert (places[7].role, places[7].type, places[7].required) == ("label", "text", True)


def test_financial_predicates_list_english_trigger_terms():
    predicates = load_catalog().predicates
    forms = {name: {t.form for t in predicates[name].triggers} for name in predicates}
    assert {"revenue", "revenues", "sales"} <= forms["revenue"]
    assert {"net income", "net loss", "net earnings"} <= forms["net_income"]
    assert {"per share", "EPS"} <= forms["earnings_per_share"]
    assert {"operating activities", "operating cash flow"} <= forms["operating_cash_flow"]
    assert forms["financial_figure"] == set()
    assert all(t.tense == "none" for p in predicates.values() for t in p.triggers)


# --- validation --------------------------------------------------------------

def _kinds():
    return {"version": "7", "kinds": [{
        "kind": "note", "languages": ["en"], "formats": ["text"],
        "attributes": [
            {"name": "author", "type": "string", "required": True},
            {"name": "year", "type": "integer", "required": False, "min": 1, "max": 3000},
            {"name": "level", "type": "enum", "required": False, "values": ["a", "b"]},
            {"name": "written_on", "type": "date", "required": False},
        ]}]}


def _catalog():
    return {"version": "9", "predicates": [{
        "id": "go", "domain": "general", "glosses": {"en": "x1 goes to x2"},
        "places": [
            {"place": 1, "role": "goer", "type": "entity", "required": True, "schemes": ["name"]},
            {"place": 2, "role": "destination", "type": "text", "required": False},
        ],
        "triggers": [{"form": "goes", "tense": "present"}]}]}


def test_valid_registries_are_accepted_and_report_their_version():
    assert parse_kinds(_kinds()).version == "7"
    catalog = parse_catalog(_catalog())
    assert catalog.version == "9"
    assert catalog.predicates["go"].places[2].required is False
    assert catalog.predicates["go"].triggers[0].tense == "present"


def test_triggers_are_optional():
    data = _catalog()
    del data["predicates"][0]["triggers"]
    assert parse_catalog(data).predicates["go"].triggers == ()


@pytest.mark.parametrize("change", [
    lambda d: d.update(extra=1),
    lambda d: d["kinds"][0].update(colour="red"),
    lambda d: d["kinds"][0]["attributes"][0].update(colour="red"),
])
def test_kinds_refuse_unknown_keys(change):
    data = _kinds()
    change(data)
    with pytest.raises(RegistryError):
        parse_kinds(data)


@pytest.mark.parametrize("change", [
    lambda d: d.update(extra=1),
    lambda d: d["predicates"][0].update(colour="red"),
    lambda d: d["predicates"][0]["places"][0].update(colour="red"),
    lambda d: d["predicates"][0]["triggers"][0].update(colour="red"),
])
def test_catalog_refuses_unknown_keys(change):
    data = _catalog()
    change(data)
    with pytest.raises(RegistryError):
        parse_catalog(data)


def test_duplicate_kinds_and_attributes_are_refused():
    data = _kinds()
    data["kinds"].append(copy.deepcopy(data["kinds"][0]))
    with pytest.raises(RegistryError):
        parse_kinds(data)
    data = _kinds()
    data["kinds"][0]["attributes"].append(copy.deepcopy(data["kinds"][0]["attributes"][0]))
    with pytest.raises(RegistryError):
        parse_kinds(data)


def test_duplicate_predicates_are_refused():
    data = _catalog()
    data["predicates"].append(copy.deepcopy(data["predicates"][0]))
    with pytest.raises(RegistryError):
        parse_catalog(data)


@pytest.mark.parametrize("numbers", [[2, 3], [1, 3], [1, 1], [2, 1], [0, 1]])
def test_places_must_be_numbered_from_one_in_order(numbers):
    data = _catalog()
    for place, number in zip(data["predicates"][0]["places"], numbers):
        place["place"] = number
    with pytest.raises(RegistryError):
        parse_catalog(data)


@pytest.mark.parametrize("change", [
    lambda p: p.update(type="colour"),                              # not one of the five types
    lambda p: p.pop("schemes"),                                     # entity without schemes
    lambda p: p.update(units=["currency"]),                         # units on an entity place
    lambda p: p.update(values=["x"]),                               # values on an entity place
    lambda p: p.update(required="yes"),
])
def test_place_types_and_constraints_are_checked(change):
    data = _catalog()
    change(data["predicates"][0]["places"][0])
    with pytest.raises(RegistryError):
        parse_catalog(data)


def test_amount_needs_units_and_enum_needs_values():
    for place in ({"place": 1, "role": "r", "type": "amount", "required": True},
                  {"place": 1, "role": "r", "type": "enum", "required": True},
                  {"place": 1, "role": "r", "type": "amount", "required": True, "units": ["furlongs"]}):
        data = _catalog()
        data["predicates"][0]["places"] = [place]
        with pytest.raises(RegistryError):
            parse_catalog(data)


def test_trigger_tense_is_checked():
    data = _catalog()
    data["predicates"][0]["triggers"][0]["tense"] = "pluperfect"
    with pytest.raises(RegistryError):
        parse_catalog(data)


@pytest.mark.parametrize("change", [
    lambda a: a.update(type="colour"),
    lambda a: a.update(min=1),                                      # min on a string attribute
    lambda a: a.update(values=["x"]),                               # values on a string attribute
    lambda a: a.pop("required"),
])
def test_attribute_types_and_constraints_are_checked(change):
    data = _kinds()
    change(data["kinds"][0]["attributes"][0])
    with pytest.raises(RegistryError):
        parse_kinds(data)


@pytest.mark.parametrize("change", [
    lambda k: k.update(formats=["pdf"]),
    lambda k: k.update(languages=[]),
    lambda k: k["attributes"][2].pop("values"),                     # enum without values
])
def test_kind_fields_are_checked(change):
    data = _kinds()
    change(data["kinds"][0])
    with pytest.raises(RegistryError):
        parse_kinds(data)


@pytest.mark.parametrize("version", ["", None, 1])
def test_version_must_be_text(version):
    data = _catalog()
    data["version"] = version
    with pytest.raises(RegistryError):
        parse_catalog(data)
    data = _kinds()
    data["version"] = version
    with pytest.raises(RegistryError):
        parse_kinds(data)
