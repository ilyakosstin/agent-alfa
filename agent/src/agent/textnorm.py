"""Нормализация текста и поиск цитат (как textnorm в news_parser: пробелы, кавычки, регистр)."""
from __future__ import annotations

import re

from rank_bm25 import BM25Okapi

_QUOTES = str.maketrans({"«": '"', "»": '"', "„": '"', "“": '"', "”": '"', "’": "'", "‘": "'",
                         "—": "-", "–": "-", " ": " ", "ё": "е"})
_WORD = re.compile(r"[\w%]+", re.U)
_STOP = {"и", "в", "на", "по", "с", "к", "о", "об", "от", "до", "за", "из", "для", "не", "что", "как", "это",
         "а", "но", "или", "у", "при", "же", "его", "ее", "их", "то", "был", "была", "были", "будет"}


def normalize(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower().translate(_QUOTES)).strip()


def tokens(s: str) -> list[str]:
    """Слова, огрублённые до первых 5 символов (дешёвый «стеммер» для русского)."""
    return [w[:5] for w in _WORD.findall(normalize(s)) if w not in _STOP and len(w) > 1]


def find_quote(text: str, quote: str) -> dict:
    """{found, normalized_match, span, closest}. span — в нормализованном тексте."""
    found = quote in text
    nt, nq = normalize(text), normalize(quote)
    i = nt.find(nq) if nq else -1
    norm = i >= 0
    closest = None
    if not norm:
        sents = [x.strip() for x in re.split(r"(?<=[.!?])\s+|\n+", text) if x.strip()]
        qt = set(tokens(quote))
        scored = [(len(qt & set(tokens(x))) / (len(qt) or 1), x) for x in sents]
        best = max(scored, default=(0, None))
        closest = best[1] if best[0] > 0.2 else None
    return {"found": found, "normalized_match": norm or found,
            "span": [i, i + len(nq)] if norm else None, "closest": closest}


class Bm25Index:
    """BM25 по списку документов; возвращает (индекс, score) только с score > 0."""

    def __init__(self, docs: list[str]):
        self._n = len(docs)
        self._bm = BM25Okapi([tokens(d) or ["_"] for d in docs]) if docs else None

    def search(self, query: str, limit: int = 10) -> list[tuple[int, float]]:
        q = tokens(query)
        if not self._bm or not q:
            return []
        scores = self._bm.get_scores(q)
        order = sorted(range(self._n), key=lambda i: -scores[i])
        return [(i, float(scores[i])) for i in order[:limit] if scores[i] > 0]
