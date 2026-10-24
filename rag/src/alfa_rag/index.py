"""Сборка и загрузка индекса: чанки с разметкой (index/chunks.jsonl) + BM25 в памяти + векторы (index/embeddings.npy)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .bm25 import BM25
from .chunking import Chunk, chunk_document, load_documents
from .embeddings import Embedder, Vectors, build_vectors
from .llm import Llm
from .markup import Markup
from .settings import Settings
from .text import tokens


def chunk_fields(c: Chunk) -> dict[str, list[str]]:
    m = c.markup or {}
    return {
        "text": tokens(c.text),
        "keywords": tokens(" ".join(m.get("keywords", [])) + " " + m.get("summary", "")),
        "headings": tokens(" ".join(c.headings) + " " + c.doc_title),
    }


@dataclass
class Index:
    chunks: list[Chunk]
    bm25: BM25
    vectors: Vectors | None = None
    embedder: Embedder | None = None

    @classmethod
    def from_chunks(cls, chunks: list[Chunk], settings: Settings, vectors: Vectors | None = None) -> "Index":
        bm = BM25(k1=settings.get("bm25.k1", 1.4), b=settings.get("bm25.b", 0.7),
                  weights=settings.get("bm25.field_weights", {"text": 1.0}))
        return cls(chunks, bm.fit([chunk_fields(c) for c in chunks]), vectors, make_embedder(settings) if vectors else None)

    @classmethod
    def load(cls, settings: Settings) -> "Index":
        path = settings.path(settings.get("index_dir", "index")) / "chunks.jsonl"
        if not path.is_file():
            raise FileNotFoundError(f"{path} not found: run `python -m alfa_rag build`")
        chunks = [Chunk(**json.loads(l)) for l in path.read_text("utf-8").splitlines() if l.strip()]
        vectors = None
        if settings.get("embeddings.enabled", True):
            vectors = Vectors.load(path.parent, chunks, settings.get("embeddings.model"))
        return cls.from_chunks(chunks, settings, vectors)

    def by_id(self, chunk_id: str) -> Chunk | None:
        for c in self.chunks:
            if c.chunk_id == chunk_id:
                return c
        return None


def make_embedder(settings: Settings) -> Embedder | None:
    if not settings.get("embeddings.enabled", True):
        return None
    return Embedder(settings.get("embeddings.model"), settings.get("embeddings.device", "cpu"),
                    settings.get("embeddings.batch_size", 16))


def build(settings: Settings, llm: Llm | None) -> dict:
    blocks_dir = settings.path(settings.get("sources.blocks_dir"))
    docs = load_documents(blocks_dir)
    ch = settings.get("chunking", {}) or {}
    chunks: list[Chunk] = []
    for d in docs:
        chunks += chunk_document(d, ch.get("max_tokens", 380), ch.get("min_tokens", 80), ch.get("table_max_tokens", 900))
    index_dir = settings.path(settings.get("index_dir", "index"))
    markup = Markup(llm, settings.path(settings.get("sources.taxonomy")), index_dir / "markup_cache.jsonl",
                    settings.get("markup.batch_size", 6))
    new = markup.apply(chunks)
    index_dir.mkdir(parents=True, exist_ok=True)
    with (index_dir / "chunks.jsonl").open("w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c.to_dict(), ensure_ascii=False) + "\n")
    embedder = make_embedder(settings)
    if embedder:
        build_vectors(chunks, embedder).save(index_dir)
    (index_dir / "documents.json").write_text(json.dumps(
        [{"doc_id": d.doc_id, "title": d.title, "date": d.date, "file": d.source_file, "blocks": len(d.blocks)}
         for d in docs], ensure_ascii=False, indent=2), "utf-8")
    return {"documents": len(docs), "chunks": len(chunks), "marked_up_new": new,
            "without_markup": sum(1 for c in chunks if not c.markup),
            "embeddings": embedder.model_name if embedder else None,
            "cost_rub": round(llm.cost_rub, 3) if llm else 0.0}
