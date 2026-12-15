"""The shape of a model reply: a list of candidates (data model: Candidate).

A candidate is one atom of a financial predicate with its places. The shape is
deliberately looser than the claim rules: any place may be unspecified. What is
acceptable is decided afterwards by the gate and the claim store, never by the
reply format.

Every object is closed and there are no open maps, so that the schema can be
sent as a structured output: places are a list that names its place, and a
value is one of a few closed shapes (spec 001's value types, or a quote for a
text place, which code turns into a span).
"""
from __future__ import annotations

from typing import Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator


class _Closed(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EntityValue(_Closed):
    scheme: str
    id: str


class PeriodValue(_Closed):
    kind: Literal["duration", "instant"]
    fiscal_year: Optional[int]
    fiscal_period: Optional[Literal["Q1", "Q2", "Q3", "Q4", "H1", "9M", "FY"]]
    start: str
    end: str


class AmountValue(_Closed):
    precision: Literal["exact", "approximate", "at_least", "at_most", "range"]
    low: str
    high: str
    stated: str
    scale: Literal["units", "thousands", "millions", "billions"]
    unit: str
    currency: Optional[str]


class QuoteValue(_Closed):
    quote: str = Field(min_length=1)
    occurrence: int = Field(default=1, ge=1)


PlaceValue = Union[EntityValue, PeriodValue, AmountValue, QuoteValue, str]


class CandidatePlace(_Closed):
    place: int = Field(ge=1)
    state: Literal["given", "unspecified", "absent"]
    value: Optional[PlaceValue] = None


class CandidateFlag(_Closed):
    reason: str
    place: Optional[int] = None
    note: Optional[str] = None


class CandidateAssumption(_Closed):
    statement: str
    place: Optional[int] = None


class Candidate(_Closed):
    quote: str = Field(min_length=1)
    quote_occurrence: int = Field(default=1, ge=1)
    predicate: str
    negated: bool = False
    places: list[CandidatePlace]
    flags: list[CandidateFlag] = []
    assumptions: list[CandidateAssumption] = []

    @field_validator("places")
    @classmethod
    def _each_place_once(cls, places: list[CandidatePlace]) -> list[CandidatePlace]:
        numbers = [p.place for p in places]
        if len(numbers) != len(set(numbers)):
            raise ValueError("a place is named more than once")
        return places


class Reply(_Closed):
    candidates: list[Candidate]
