"""Оценка «из посылки следует гипотеза» (SPEC_tags.md §8.1) — без нейросети (раньше здесь был кросс-энкодер NLI).

P_ent(A, B) — доля содержательных слов гипотезы B (в леммах, с мягким сопоставлением по основе слова), которые встречаются в посылке A.
P_con всегда 0: противоречие без модели не определяется, а SPECIAL с отрицаниями отсекаются на этапе нормализации (normalize.py).
Направление всегда (посылка, гипотеза), как у настоящего NLI, поэтому остальной код модуля не менялся.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

from .embed import lemmas

NAME = "lemma-containment-v1"
STEM = 5


@dataclass
class EntailStats:
    calls: int = 0          # число вызовов scores
    pairs: int = 0          # число пар (посылка, гипотеза)
    seconds: float = 0.0


class EntailScorer:
    name = NAME

    def __init__(self):
        self.stats = EntailStats()

    @staticmethod
    def _containment(premise: str, hypothesis: str) -> float:
        hyp = set(lemmas(hypothesis))
        if not hyp:
            return 0.0
        prem = set(lemmas(premise))
        stems = {w[:STEM] for w in prem if len(w) > STEM}
        covered = sum(1 for h in hyp if h in prem or (len(h) > STEM and h[:STEM] in stems))
        return covered / len(hyp)

    def scores(self, pairs: list[tuple[str, str]]) -> list[tuple[float, float]]:
        """P_ent, P_con для каждой пары (посылка, гипотеза)."""
        t0 = time.perf_counter()
        out = [(self._containment(p, h), 0.0) for p, h in pairs]
        self.stats.calls += 1
        self.stats.pairs += len(pairs)
        self.stats.seconds += time.perf_counter() - t0
        return out

    def p_ent(self, premise: str, hypothesis: str) -> float:
        return self.scores([(premise, hypothesis)])[0][0]

    def p_con(self, premise: str, hypothesis: str) -> float:
        return 0.0


_SHARED: EntailScorer | None = None


def get_shared_entail() -> EntailScorer:
    global _SHARED
    if _SHARED is None:
        _SHARED = EntailScorer()
    return _SHARED
