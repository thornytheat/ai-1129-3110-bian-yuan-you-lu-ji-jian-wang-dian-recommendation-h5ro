from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True, slots=True)
class PostalStation:
    key: str
    revision: int
    published: datetime
    active_from: datetime
    active_to: datetime | None
    status: str
    title: str
    index_text: str
    group: str
    facts: dict[str, Any]

    def business_row(self):
        return {**self.facts,'id':self.key}


@dataclass(frozen=True, slots=True)
class Isolation:
    key: str
    reason: str


@dataclass(frozen=True, slots=True)
class PostalRoadMap:
    rows: tuple[PostalStation, ...]
    isolated: tuple[Isolation, ...]
    stamp: str

    def assert_unique(self):
        if len({row.key for row in self.rows})!=len(self.rows):
            raise ValueError('同一标识在快照中有多条记录')
