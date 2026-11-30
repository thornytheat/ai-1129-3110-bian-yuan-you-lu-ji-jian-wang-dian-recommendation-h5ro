from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True, slots=True)
class Span:
    term: str
    start: int
    end: int

    def excerpt(self, raw: str) -> str:
        return raw[self.start:self.end]


@dataclass(frozen=True, slots=True)
class Possibility:
    """A parcel type metered against a weight, valid only as a pair."""
    parcel: str
    weight: int

    @property
    def key(self):
        return f'{self.parcel}|{self.weight}'

    def as_receipt(self):
        return {'id': self.key, 'parcel': self.parcel, 'weight': self.weight}


@dataclass(frozen=True, slots=True)
class ClarificationAnswer:
    dimension: str | None
    value: str | int | None
    pair: Possibility | None
    clarification_id: str | None = None

    def as_receipt(self):
        receipt = {'clarification_id': self.clarification_id, 'dimension': self.dimension,
                   'value': self.value}
        if self.pair is not None:
            receipt['pair'] = self.pair.as_receipt()
        return receipt


def _plain(value):
    return {'parcel': value.parcel, 'weight': value.weight}


@dataclass(frozen=True, slots=True)
class DispatchOrder:
    text: str
    as_of: datetime
    parcel_requirements: dict[str, Any]
    terms: tuple[Span, ...]
    top_k: int
    possibilities: tuple[Possibility, ...] = ()
    original_possibilities: tuple[Possibility, ...] = ()
    answer: ClarificationAnswer | None = None
    stamp: str | None = None

    @property
    def distinct_terms(self) -> frozenset[str]:
        return frozenset(span.term for span in self.terms)

    @property
    def unconfirmed(self):
        return len(self.original_possibilities) > 1

    def payload(self):
        """The original order in wire form, ready to carry one clarification answer."""
        criteria = {'origin': self.parcel_requirements['origin'],
                    'ready': self.parcel_requirements['ready'],
                    'max_cost': self.parcel_requirements['max_cost'],
                    'closed': list(self.parcel_requirements['closed'])}
        if self.unconfirmed:
            criteria['possibilities'] = [_plain(item) for item in self.original_possibilities]
        else:
            criteria['parcel'] = self.original_possibilities[0].parcel
            criteria['weight'] = self.original_possibilities[0].weight
        return {'text': self.text, 'as_of': (self.stamp or self.as_of.isoformat()), 'top_k': self.top_k,
                'criteria': criteria}

    @property
    def asked(self):
        return self.answer is not None

    def requirements_for(self, possibility):
        return {**self.parcel_requirements, 'parcel': possibility.parcel,
                'weight': possibility.weight}


class RequestError(ValueError):
    def __init__(self, errors: dict[str, str]):
        super().__init__('查询参数需要修正')
        self.errors = errors
