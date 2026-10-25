"""Эмбеддинги (SPEC §15): провайдеры api | local | hash | none. Недоступность провайдера не останавливает работу."""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Protocol

import numpy as np


class Embedder(Protocol):
    name: str
    dim: int
    available: bool

    def embed(self, texts: list[str]) -> np.ndarray | None: ...


def _norm_text(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]+", " ", (t or "").lower().replace("ё", "е"))).strip()


class HashEmbedder:
    """Детерминированный признаковый хеш по словам и символьным 3–5-граммам. Без зависимостей; лексический запасной вариант."""
    name = "hash"
    available = True

    def __init__(self, dim: int = 384):
        self.dim = dim

    def _vec(self, text: str) -> np.ndarray:
        v = np.zeros(self.dim, dtype=np.float32)
        toks = _norm_text(text).split()
        feats = [("w", w[:6]) for w in toks]                      # грубая основа слова: переносит падежные окончания
        for w in toks:
            w2 = f"^{w}$"
            for n in (3, 4, 5):
                feats += [("c", w2[i:i + n]) for i in range(max(0, len(w2) - n + 1))]
        for kind, f in feats:
            h = int.from_bytes(hashlib.blake2b(f"{kind}:{f}".encode(), digest_size=8).digest(), "little")
            v[h % self.dim] += 1.0 if (h >> 63) & 1 else -1.0
        n = float(np.linalg.norm(v))
        return v / n if n else v

    def embed(self, texts: list[str]) -> np.ndarray:
        return np.stack([self._vec(t) for t in texts]) if texts else np.zeros((0, self.dim), dtype=np.float32)


class NoneEmbedder:
    name = "none"
    dim = 0
    available = False

    def embed(self, texts: list[str]):
        return None


class LocalEmbedder:
    """sentence-transformers (extra local-embeddings), по умолчанию intfloat/multilingual-e5-small."""

    def __init__(self, model: str = "intfloat/multilingual-e5-small"):
        self.model_name = model
        self.name = f"local:{model.split('/')[-1]}"
        self.dim = 384
        self._m = None
        self.available = True

    def embed(self, texts: list[str]):
        try:
            if self._m is None:
                from sentence_transformers import SentenceTransformer
                self._m = SentenceTransformer(self.model_name)
            return np.asarray(self._m.encode([f"query: {t}" for t in texts], normalize_embeddings=True), dtype=np.float32)
        except Exception:
            self.available = False
            return None


class ApiEmbedder:
    """OpenAI-совместимый /embeddings (модель LLM_EMBEDDING_MODEL). На API кейса сейчас недоступен → available=False."""

    def __init__(self, base_url: str, api_key: str, model: str, dim: int = 384):
        self.name, self.dim, self.model = "api", dim, model
        self.available = bool(model and api_key)
        self._cli = None
        self._args = (base_url, api_key)

    def embed(self, texts: list[str]):
        if not self.available:
            return None
        try:
            if self._cli is None:
                from openai import OpenAI
                self._cli = OpenAI(base_url=self._args[0], api_key=self._args[1], timeout=60)
            r = self._cli.embeddings.create(model=self.model, input=texts)
            a = np.asarray([d.embedding for d in sorted(r.data, key=lambda d: d.index)], dtype=np.float32)
            if a.shape[1] != self.dim:
                self.available = False
                return None
            return a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-9)
        except Exception:
            self.available = False
            return None


class CachedEmbedder:
    """Обёртка с дисковым кэшем по (name, sha(text))."""

    def __init__(self, inner: Embedder, cache_dir: Path | None = None):
        self.inner, self.cache_dir = inner, cache_dir
        self.name, self.dim = inner.name, inner.dim
        self._mem: dict[str, np.ndarray] = {}
        if cache_dir:
            cache_dir.mkdir(parents=True, exist_ok=True)

    @property
    def available(self) -> bool:
        return self.inner.available

    def _key(self, t: str) -> str:
        return hashlib.sha256(f"{self.inner.name}\0{t}".encode()).hexdigest()[:32]

    def embed(self, texts: list[str]):
        if not self.inner.available:
            return None
        out: list[np.ndarray | None] = []
        miss: list[tuple[int, str]] = []
        for i, t in enumerate(texts):
            k = self._key(t)
            v = self._mem.get(k)
            if v is None and self.cache_dir and (self.cache_dir / f"{k}.json").exists():
                v = np.asarray(json.loads((self.cache_dir / f"{k}.json").read_text()), dtype=np.float32)
                self._mem[k] = v
            out.append(v)
            if v is None:
                miss.append((i, t))
        if miss:
            res = self.inner.embed([t for _, t in miss])
            if res is None:
                return None
            for (i, t), v in zip(miss, res):
                k = self._key(t)
                self._mem[k] = v
                out[i] = v
                if self.cache_dir:
                    (self.cache_dir / f"{k}.json").write_text(json.dumps([round(float(x), 5) for x in v]))
        return np.stack(out) if out else np.zeros((0, self.dim), dtype=np.float32)


def cosine(a, b) -> float:
    a, b = np.asarray(a, dtype=np.float32), np.asarray(b, dtype=np.float32)
    if a.shape != b.shape:                      # векторы разных моделей несравнимы
        return 0.0
    d = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(a @ b) / d if d else 0.0


def make_embedder(provider: str, *, dim: int = 384, cache_dir: Path | None = None, env: dict | None = None) -> Embedder:
    env = env or {}
    if provider == "hash":
        inner: Embedder = HashEmbedder(dim)
    elif provider == "local":
        inner = LocalEmbedder(env.get("model", "intfloat/multilingual-e5-small"))
    elif provider == "api":
        inner = ApiEmbedder(env.get("base_url", ""), env.get("api_key", ""), env.get("model", ""), dim)
    else:
        return NoneEmbedder()
    return CachedEmbedder(inner, cache_dir)
