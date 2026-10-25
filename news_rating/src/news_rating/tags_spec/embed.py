"""Эмбеддинг-модель для словаря тегов и SPECIAL (SPEC_tags.md §8.1): мультиязычная, нормализованные векторы.

По умолчанию intfloat/multilingual-e5-base — та же модель, которую репозиторий уже использует в news_parser
и rag (см. README «Модели и бюджет»); здесь используется отдельный экземпляр, т.к. модуль тегов изолирован.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass

import numpy as np

DEFAULT_MODEL = "intfloat/multilingual-e5-base"


@dataclass
class EmbedStats:
    calls: int = 0
    texts: int = 0
    seconds: float = 0.0


class TagEmbedder:
    name = DEFAULT_MODEL

    def __init__(self, model: str = DEFAULT_MODEL, device: str | None = None):
        self.model_name = model
        self._m = None
        self._device = device
        self.dim: int | None = None
        self.stats = EmbedStats()
        self._lock = threading.Lock()         # см. nli.py: торч-модель — процесс-синглтон, forward не потокобезопасен

    def _ensure(self) -> None:
        if self._m is not None:
            return
        with self._lock:
            if self._m is not None:            # двойная проверка: гонка потоков при первой загрузке
                return
            from sentence_transformers import SentenceTransformer
            m = SentenceTransformer(self.model_name, device=self._device or "cpu")   # см. nli.py: CPU по умолчанию
            get_dim = getattr(m, "get_embedding_dimension", None) or m.get_sentence_embedding_dimension
            self.dim = get_dim()
            self._m = m

    def embed(self, texts: list[str], kind: str = "passage") -> np.ndarray:
        """kind: 'query' | 'passage' — e5-конвенция префикса; для симметричного сравнения тегов используем 'passage'."""
        if not texts:
            return np.zeros((0, self.dim or 768), dtype=np.float32)
        self._ensure()
        t0 = time.perf_counter()
        prefixed = [f"{kind}: {t}" for t in texts]
        with self._lock:
            vecs = self._m.encode(prefixed, normalize_embeddings=True, convert_to_numpy=True)
        self.stats.calls += 1
        self.stats.texts += len(texts)
        self.stats.seconds += time.perf_counter() - t0
        return np.asarray(vecs, dtype=np.float32)

    def embed_one(self, text: str, kind: str = "passage") -> np.ndarray:
        return self.embed([text], kind=kind)[0]


_SHARED: dict[tuple[str, str | None], "TagEmbedder"] = {}


def get_shared_embedder(model: str = DEFAULT_MODEL, device: str | None = None) -> "TagEmbedder":
    """Процесс-синглтон: несколько TagsSpecEngine (напр. несколько Resources в одном процессе — тесты,
    RatingService) не должны держать в памяти несколько копий одной и той же модели."""
    key = (model, device)
    if key not in _SHARED:
        _SHARED[key] = TagEmbedder(model, device)
    return _SHARED[key]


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
