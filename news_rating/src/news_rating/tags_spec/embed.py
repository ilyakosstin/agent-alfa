"""Эмбеддинги для словаря тегов и SPECIAL (SPEC_tags.md §8.1) — лёгкие, без нейросетей и без torch.

Вектор — хешированный «мешок лемм»: леммы слов (pymorphy3), их укороченные основы (мягко склеивают словоформы) и биграммы лемм
хешируются в пространство фиксированной размерности, веса сублинейные (1 + ln tf), вектор нормализован. Косинус двух таких
векторов — мера пересечения содержательных слов: для сравнения коротких описаний тегов и формулировок SPECIAL этого хватает,
а запускается мгновенно, детерминированно и без загрузки моделей.
"""
from __future__ import annotations

import hashlib
import math
import re
import threading
import time
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

DIM = 768
NAME = "lemma-hash-v1"

_WORD = re.compile(r"[а-яёa-z0-9]+", re.I)
_STOP = frozenset("""и в во не что он на я с со как а то все она так его но да ты к у же вы за бы по только ее мне было вот от меня еще нет о из ему
теперь когда даже ну вдруг ли если уже или ни быть был него до вас нибудь опять уж вам ведь там потом себя ничего ей может они тут где есть
надо ней для мы тебя их чем была сам чтоб без будто чего раз тоже себе под будет ж тогда кто этот того потому этого какой совсем ним здесь
этом один почти мой тем чтобы нее сейчас были куда зачем всех никогда можно при наконец два об другой хоть после над больше тот через эти нас
про всего них какая много разве три эту моя впрочем хорошо свою этой перед иногда лучше чуть том нельзя такой им более всегда конечно всю между
также связан связана связано связаны компания компании""".split())

_morph = None
_morph_lock = threading.Lock()


def _analyzer():
    global _morph
    if _morph is None:
        with _morph_lock:
            if _morph is None:
                import pymorphy3
                _morph = pymorphy3.MorphAnalyzer()
    return _morph


@lru_cache(maxsize=100_000)
def _lemma(word: str) -> str:
    return _analyzer().parse(word)[0].normal_form.replace("ё", "е")


def lemmas(text: str) -> list[str]:
    """Содержательные леммы текста в исходном порядке (без стоп-слов и однобуквенных токенов)."""
    out = []
    for w in _WORD.findall((text or "").lower()):
        if len(w) < 2:
            continue
        lemma = w if w.isdigit() else _lemma(w)
        if lemma not in _STOP:
            out.append(lemma)
    return out


def _slot(feature: str, dim: int) -> tuple[int, float]:
    h = int.from_bytes(hashlib.md5(feature.encode()).digest()[:8], "little")
    return h % dim, 1.0 if (h >> 40) & 1 else -1.0


@dataclass
class EmbedStats:
    calls: int = 0
    texts: int = 0
    seconds: float = 0.0


class TagEmbedder:
    name = NAME

    def __init__(self, dim: int = DIM):
        self.dim = dim
        self.stats = EmbedStats()

    def _vec(self, text: str) -> np.ndarray:
        ls = lemmas(text)
        counts: dict[str, float] = {}
        for i, lemma in enumerate(ls):
            counts[f"w:{lemma}"] = counts.get(f"w:{lemma}", 0.0) + 1.0
            if len(lemma) > 5:
                counts[f"s:{lemma[:5]}"] = counts.get(f"s:{lemma[:5]}", 0.0) + 0.5      # основа слова: «строительство» ~ «строительный»
            if i:
                counts[f"b:{ls[i - 1]} {lemma}"] = counts.get(f"b:{ls[i - 1]} {lemma}", 0.0) + 0.5
        v = np.zeros(self.dim, dtype=np.float32)
        for feature, tf in counts.items():
            idx, sign = _slot(feature, self.dim)
            v[idx] += sign * (1.0 + math.log(tf))
        n = float(np.linalg.norm(v))
        return v / n if n else v

    def embed(self, texts: list[str], kind: str = "passage") -> np.ndarray:
        """kind оставлен для совместимости с интерфейсом моделей (query/passage); для хеширования не нужен."""
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        t0 = time.perf_counter()
        out = np.stack([self._vec(t) for t in texts])
        self.stats.calls += 1
        self.stats.texts += len(texts)
        self.stats.seconds += time.perf_counter() - t0
        return out

    def embed_one(self, text: str, kind: str = "passage") -> np.ndarray:
        return self.embed([text], kind=kind)[0]


_SHARED: TagEmbedder | None = None


def get_shared_embedder() -> TagEmbedder:
    global _SHARED
    if _SHARED is None:
        _SHARED = TagEmbedder()
    return _SHARED


def cosine(a, b) -> float:
    a, b = np.asarray(a, dtype=np.float32), np.asarray(b, dtype=np.float32)
    d = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(a @ b) / d if d else 0.0


def top_k_cosine(query: np.ndarray, matrix: np.ndarray, codes: list[str], k: int) -> list[tuple[str, float]]:
    """k ближайших по косинусу строк matrix (уже нормализованных) к query. SPEC §6.4/§6.5 используют эмбеддинг-поиск кандидатов."""
    if matrix.shape[0] == 0:
        return []
    qn = query / (np.linalg.norm(query) or 1.0)
    sims = matrix @ qn
    idx = np.argsort(-sims)[:k]
    return [(codes[i], float(sims[i])) for i in idx]
