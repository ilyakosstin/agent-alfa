"""BM25 по нескольким полям (BM25F-подобно: взвешенная сумма term frequency по полям)."""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field


@dataclass
class BM25:
    k1: float = 1.4
    b: float = 0.7
    weights: dict[str, float] = field(default_factory=lambda: {"text": 1.0})
    docs: list[Counter] = field(default_factory=list)
    lengths: list[float] = field(default_factory=list)
    df: Counter = field(default_factory=Counter)
    avg_len: float = 0.0

    def fit(self, fields_per_doc: list[dict[str, list[str]]]) -> "BM25":
        self.docs, self.lengths, self.df = [], [], Counter()
        for fields in fields_per_doc:
            tf: Counter = Counter()
            length = 0.0
            for name, toks in fields.items():
                w = self.weights.get(name, 1.0)
                for t in toks:
                    tf[t] += w
                length += w * len(toks)
            self.docs.append(tf)
            self.lengths.append(length)
            self.df.update(tf.keys())
        self.avg_len = sum(self.lengths) / len(self.lengths) if self.lengths else 0.0
        return self

    def idf(self, term: str) -> float:
        n, df = len(self.docs), self.df.get(term, 0)
        return math.log(1 + (n - df + 0.5) / (df + 0.5))

    def scores(self, query: list[str]) -> list[float]:
        q = Counter(query)
        out = []
        for tf, length in zip(self.docs, self.lengths):
            s = 0.0
            norm = self.k1 * (1 - self.b + self.b * length / (self.avg_len or 1))
            for term, qf in q.items():
                f = tf.get(term)
                if f:
                    s += self.idf(term) * f * (self.k1 + 1) / (f + norm) * (1 + 0.2 * (qf - 1))
            out.append(s)
        return out

    def top(self, query: list[str], k: int) -> list[tuple[int, float]]:
        sc = self.scores(query)
        order = sorted(range(len(sc)), key=lambda i: -sc[i])
        return [(i, sc[i]) for i in order[:k] if sc[i] > 0]


def rrf(rankings: list[list[int]], k: int = 60) -> list[tuple[int, float]]:
    """Reciprocal Rank Fusion нескольких списков (для нескольких формулировок запроса)."""
    score: Counter = Counter()
    for ranking in rankings:
        for rank, i in enumerate(ranking):
            score[i] += 1.0 / (k + rank + 1)
    return score.most_common()
