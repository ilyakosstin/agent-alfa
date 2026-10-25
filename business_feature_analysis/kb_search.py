"""RAG-база экономических знаний (задача 3): индексация economic_kb/*.md и семантический поиск по ней.

Эмбеддинги — та же модель, что в news_rating/tags_spec (intfloat/multilingual-e5-base) — для единообразия
с остальным репозиторием и чтобы не грузить вторую модель в памяти, если business_feature_analysis когда-нибудь
будет работать в одном процессе с news_rating. Хранилище — плоский .npz (корпус маленький, ~12 документов,
десятки чанков — полноценная векторная БД избыточна).
"""
from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np

R = Path(__file__).resolve().parent
KB_DIR = R / "economic_kb"
INDEX_PATH = R / "kb_index.npz"
META_PATH = R / "kb_index.meta.json"

EMBED_MODEL = "intfloat/multilingual-e5-base"


@dataclass
class Chunk:
    doc: str          # имя файла-источника
    title: str         # заголовок документа (# ...)
    text: str


def _split_chunks(path: Path) -> list[Chunk]:
    raw = path.read_text("utf-8")
    title_m = re.match(r"#\s+(.+)", raw)
    title = title_m.group(1).strip() if title_m else path.stem
    body = raw[title_m.end():] if title_m else raw
    parts = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    return [Chunk(doc=path.name, title=title, text=p) for p in parts]


def load_corpus() -> list[Chunk]:
    chunks: list[Chunk] = []
    for p in sorted(KB_DIR.glob("*.md")):
        chunks.extend(_split_chunks(p))
    return chunks


class _Embedder:
    """Минимальная копия tags_spec.embed.TagEmbedder — чтобы business_feature_analysis не зависел от пакета
    news_rating (разные venv). Тот же embedder, те же e5-префиксы «query:»/«passage:», тот же локинг на поток."""

    def __init__(self, model: str = EMBED_MODEL):
        self.model_name = model
        self._m = None
        self._lock = threading.Lock()
        self.dim: int | None = None

    def _ensure(self) -> None:
        if self._m is not None:
            return
        with self._lock:
            if self._m is not None:
                return
            from sentence_transformers import SentenceTransformer
            m = SentenceTransformer(self.model_name, device="cpu")
            get_dim = getattr(m, "get_embedding_dimension", None) or m.get_sentence_embedding_dimension
            self.dim = get_dim()
            self._m = m

    def embed(self, texts: list[str], kind: str = "passage") -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim or 768), dtype=np.float32)
        self._ensure()
        prefixed = [f"{kind}: {t}" for t in texts]
        with self._lock:
            vecs = self._m.encode(prefixed, normalize_embeddings=True, convert_to_numpy=True)
        return np.asarray(vecs, dtype=np.float32)


_embedder = _Embedder()


def build_index() -> None:
    chunks = load_corpus()
    texts = [c.text for c in chunks]
    vecs = _embedder.embed(texts, kind="passage")
    np.savez(INDEX_PATH, vectors=vecs)
    META_PATH.write_text(json.dumps([{"doc": c.doc, "title": c.title, "text": c.text} for c in chunks],
                                    ensure_ascii=False, indent=1), "utf-8")
    print(f"built kb_index: {len(chunks)} чанков из {len(set(c.doc for c in chunks))} документов, dim={vecs.shape[1]}")


class EconomicKB:
    """Используется агентом как инструмент search_economic_knowledge(query, k)."""

    def __init__(self):
        if not INDEX_PATH.exists():
            build_index()
        self._vectors = np.load(INDEX_PATH)["vectors"]
        self._meta = json.loads(META_PATH.read_text("utf-8"))

    def search(self, query: str, k: int = 4) -> list[dict]:
        qv = _embedder.embed([query], kind="query")[0]
        sims = self._vectors @ qv
        idx = np.argsort(-sims)[:k]
        return [{"doc": self._meta[i]["doc"], "title": self._meta[i]["title"], "text": self._meta[i]["text"],
                "score": round(float(sims[i]), 4)} for i in idx]


if __name__ == "__main__":
    build_index()
    kb = EconomicKB()
    for q in ["компания с плавающей ставкой по кредиту", "зависимость от импортного оборудования", "дефицит кадров в общепите"]:
        print("\n>>>", q)
        for r in kb.search(q, k=2):
            print(f"  [{r['score']}] {r['title']} ({r['doc']}): {r['text'][:120]}...")
