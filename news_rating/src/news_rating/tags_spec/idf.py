"""Вес тега для сводной оценки R (SPEC_tags.md §7.3): idf по fixed_closed компаний; пересчитывается при изменении набора компаний."""
from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass
class Idf:
    n_companies: int = 0
    df: dict[str, int] = field(default_factory=dict)        # сколько компаний содержат тег в fixed_closed
    _mean: float | None = None

    @classmethod
    def build(cls, fixed_closed_sets: list[list[str]]) -> "Idf":
        df: dict[str, int] = {}
        for tags in fixed_closed_sets:
            for t in set(tags):
                df[t] = df.get(t, 0) + 1
        return cls(len(fixed_closed_sets), df)

    def __call__(self, code: str) -> float:
        """idf(t) = ln(N/n_t); N<1 или t не встречался — максимально информативный (редкий) тег, idf=ln(N+1)."""
        n = self.df.get(code, 0)
        if self.n_companies <= 0:
            return 1.0
        if n <= 0:
            return math.log(self.n_companies + 1)
        return math.log(self.n_companies / n) if self.n_companies > n else 0.0

    def mean(self, codes: list[str]) -> float:
        """w̄ — среднее idf по словарю (SPEC §7.3, вес SPECIAL)."""
        if self._mean is None:
            vals = [self(c) for c in codes]
            self._mean = sum(vals) / len(vals) if vals else 1.0
        return self._mean
