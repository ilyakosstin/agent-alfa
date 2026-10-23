"""Локальные эмбеддинги (sentence-transformers) для векторного поиска.

Векторы чанков считаются при `build` и кэшируются в `index/embeddings.npy` (+ `embeddings.json`: модель и id чанков).
Если модель не установлена или кэш собран другой моделью — поиск работает без векторов (только BM25).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .chunking import Chunk


def passage_text(c: Chunk) -> str:
    """Текст чанка для эмбеддинга: название документа и путь заголовков дают контекст коротким фрагментам."""
    return f"{c.doc_title}. {' / '.join(c.headings)}\n{c.text}"


class Embedder:
    def __init__(self, model: str, device: str = "cpu", batch_size: int = 16):
        self.model_name = model
        self.device = device
        self.batch_size = batch_size
        self._model = None
        # e5 обучены с префиксами query:/passage:
        self.prefixes = ("query: ", "passage: ") if "e5" in model.lower() else ("", "")

    def _load(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name, device=self.device)
        return self._model

    def encode(self, texts: list[str], kind: str = "passage") -> np.ndarray:
        prefix = self.prefixes[0] if kind == "query" else self.prefixes[1]
        vecs = self._load().encode([prefix + t for t in texts], batch_size=self.batch_size,
                                   normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(vecs, dtype=np.float32)


class Vectors:
    """Матрица векторов чанков (строки нормированы) и поиск по косинусу."""

    def __init__(self, matrix: np.ndarray, chunk_ids: list[str], model: str):
        self.matrix = matrix
        self.chunk_ids = chunk_ids
        self.model = model

    def top(self, query_vec: np.ndarray, k: int) -> list[tuple[int, float]]:
        sims = self.matrix @ query_vec
        order = np.argsort(-sims)[:k]
        return [(int(i), float(sims[i])) for i in order]

    def save(self, index_dir: Path) -> None:
        np.save(index_dir / "embeddings.npy", self.matrix)
        (index_dir / "embeddings.json").write_text(
            json.dumps({"model": self.model, "dim": int(self.matrix.shape[1]), "chunk_ids": self.chunk_ids},
                       ensure_ascii=False), "utf-8")

    @classmethod
    def load(cls, index_dir: Path, chunks: list[Chunk], model: str) -> "Vectors | None":
        meta_path, npy = index_dir / "embeddings.json", index_dir / "embeddings.npy"
        if not (meta_path.is_file() and npy.is_file()):
            return None
        meta = json.loads(meta_path.read_text("utf-8"))
        if meta.get("model") != model or meta.get("chunk_ids") != [c.chunk_id for c in chunks]:
            return None              # другая модель или чанки изменились — нужен `build`
        return cls(np.load(npy), meta["chunk_ids"], model)


def build_vectors(chunks: list[Chunk], embedder: Embedder) -> Vectors:
    return Vectors(embedder.encode([passage_text(c) for c in chunks]), [c.chunk_id for c in chunks],
                   embedder.model_name)
