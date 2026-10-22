"""Адаптер под инструменты агента (agent/TOOLS.md): `search_alfa_kb` и `get_alfa_doc`.

Ссылки — `alfa:<doc_id>#p<NN>`, где `pNN` — номер чанка (секционного фрагмента) документа. Формат документа
совпадает с мок-форматом агента (`{doc_id, title, date, tags, paragraphs: [{id, text}]}`), поэтому реальная база
подключается вместо мока без изменений в агенте.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from .chunking import Chunk
from .index import Index
from .llm import Llm
from .search import Filters, Searcher
from .settings import Settings


def para_id(c: Chunk) -> str:
    return f"p{c.idx:02d}"


def ref(c: Chunk) -> str:
    return f"alfa:{c.doc_id}#{para_id(c)}"


class AlfaKB:
    def __init__(self, settings: Settings | None = None, use_llm: bool = True, index: Index | None = None):
        self.settings = settings or Settings.load()
        self.index = index or Index.load(self.settings)
        self.llm = Llm(self.settings) if use_llm and self.settings.api_key else None
        self.searcher = Searcher(self.index, self.settings, self.llm)

    def search_alfa_kb(self, query: str, tags: dict | None = None, top_k: int = 5) -> dict:
        tags = tags or {}
        f = Filters(macro_factors=tags.get("macro_factors") or None, okved_sections=tags.get("okved_sections") or None,
                    event_types=tags.get("event_types") or None)
        hits, trace = self.searcher.search(query, k=top_k, filters=f if any(tags.values()) else None)
        return {"results": [{"ref": ref(h.chunk), "doc_id": h.chunk.doc_id, "doc_title": h.chunk.doc_title,
                             "doc_date": h.chunk.doc_date, "text": h.chunk.text, "score": round(h.score, 4),
                             "rerank": h.rerank, "pages": h.chunk.pages, "stance": (h.chunk.markup or {}).get("stance"),
                             "cite": h.chunk.cite()} for h in hits],
                "trace": {"rewrites": trace.rewrites, "candidates": len(trace.candidates)}}

    def get_alfa_doc(self, doc_id: str, para_ids: list[str] | None = None) -> dict:
        chunks = [c for c in self.index.chunks if c.doc_id == doc_id]
        if not chunks:
            return {"error": "not_found", "message": f"unknown doc_id {doc_id}"}
        doc = doc_view(chunks)
        if para_ids:
            doc["paragraphs"] = [p for p in doc["paragraphs"] if p["id"] in set(para_ids)]
        return doc


def doc_view(chunks: list[Chunk]) -> dict:
    tags: dict[str, Counter] = {"macro_factors": Counter(), "okved_sections": Counter(), "event_types": Counter()}
    for c in chunks:
        m = c.markup or {}
        tags["macro_factors"].update(m.get("macro_factors", []))
        tags["okved_sections"].update(m.get("okved_sections", []))
        if m.get("event_type"):
            tags["event_types"][m["event_type"]] += 1
    c0 = chunks[0]
    return {"doc_id": c0.doc_id, "title": c0.doc_title, "date": c0.doc_date,
            "tags": {k: [x for x, _ in v.most_common(6)] for k, v in tags.items()},
            "paragraphs": [{"id": para_id(c), "text": c.text, "pages": c.pages, "headings": c.headings,
                            "stance": (c.markup or {}).get("stance")} for c in chunks]}


def export(index: Index, out_dir: Path) -> int:
    """Выгрузить корпус в формат alfa_kb агента: <out>/<doc_id>.json."""
    out_dir.mkdir(parents=True, exist_ok=True)
    by_doc: dict[str, list[Chunk]] = {}
    for c in index.chunks:
        by_doc.setdefault(c.doc_id, []).append(c)
    for doc_id, chunks in by_doc.items():
        (out_dir / f"{doc_id}.json").write_text(json.dumps(doc_view(chunks), ensure_ascii=False, indent=2), "utf-8")
    return len(by_doc)
