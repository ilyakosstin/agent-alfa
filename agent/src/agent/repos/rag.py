"""База знаний Альфы через проект ../rag (alfa_rag): BM25 + векторы (e5-base), LLM-переформулировка и реранкинг.

Реализует протокол AlfaKB; ссылки те же — `alfa:<doc_id>#pNN`. Индекс и модели загружаются один раз на процесс.
"""
from __future__ import annotations

import threading
from functools import lru_cache
from pathlib import Path

from ..config import ROOT, Env
from ..log import log
from ..schemas import AlfaDoc, AlfaPara, AlfaTags

_lock = threading.Lock()


def rag_root(cfg_root: str) -> Path:
    p = Path(cfg_root)
    return p if p.is_absolute() else (ROOT / p).resolve()


def rag_available(cfg_root: str = "../rag") -> bool:
    root = rag_root(cfg_root)
    try:
        import alfa_rag  # noqa: F401
    except ImportError:
        return False
    return (root / "index" / "chunks.jsonl").exists()


@lru_cache(maxsize=4)
def _load(root: str, use_llm: bool, rerank: bool):
    from alfa_rag.kb import AlfaKB
    from alfa_rag.settings import Settings

    s = Settings.load(Path(root))
    env = Env()
    if not s.api_key and env.llm_api_key:          # ключ и модели берём из agent/.env, если у rag своего .env нет
        s.api_key, s.api_base = env.llm_api_key, env.llm_api_base_url or s.api_base
        for role, mid in (("fast", env.llm_fast_model), ("strong", env.llm_strong_model)):
            if mid:
                s.models[role] = mid
    s.cfg.setdefault("search", {})["rerank"] = rerank
    return AlfaKB(s, use_llm=use_llm)


class RagAlfaKB:
    def __init__(self, root: str = "../rag", use_llm: bool = True, rerank: bool = True):
        self._kb = _load(str(rag_root(root)), use_llm, rerank)
        self._docs: dict[str, AlfaDoc] = {}

    @property
    def llm_enabled(self) -> bool:
        return self._kb.llm is not None

    def search(self, query: str, tags: dict | None, top_k: int) -> list[dict]:
        with _lock:                                  # Llm.calls общий; поиск короткий
            n0 = len(self._kb.llm.calls) if self._kb.llm else 0
            res = self._kb.search_alfa_kb(query, tags=tags, top_k=top_k)
            calls = self._kb.llm.calls[n0:] if self._kb.llm else []
        tr = res["trace"]
        cost = round(sum(c.cost_rub for c in calls), 4)
        log.info("RAG: «%s» → %d фрагментов; переформулировки: %s; LLM-вызовов %d (%.3f ₽)", query[:80],
                 len(res["results"]), "; ".join(tr["rewrites"]) or "—", len(calls), cost,
                 extra={"kind": "rag", "data": {"query": query, "rewrites": tr["rewrites"],
                                                "candidates": tr["candidates"], "llm_calls": len(calls),
                                                "cost_rub": cost}})
        return [{"ref": r["ref"], "doc_id": r["doc_id"], "doc_title": r["doc_title"], "doc_date": r["doc_date"],
                 "text": r["text"], "score": r["score"], "rerank": r["rerank"], "cite": r["cite"],
                 "stance": r["stance"], "pages": r["pages"]} for r in res["results"]]

    def get(self, doc_id: str) -> AlfaDoc | None:
        if doc_id in self._docs:
            return self._docs[doc_id]
        d = self._kb.get_alfa_doc(doc_id)
        if "error" in d:
            return None
        doc = AlfaDoc(doc_id=d["doc_id"], title=d["title"], date=d["date"] or "",
                      tags=AlfaTags(**{k: d["tags"].get(k, []) for k in ("macro_factors", "okved_sections", "event_types")}),
                      paragraphs=[AlfaPara(id=p["id"], text=p["text"]) for p in d["paragraphs"]])
        self._docs[doc_id] = doc
        return doc

    def all(self) -> list[AlfaDoc]:
        ids = sorted({c.doc_id for c in self._kb.index.chunks})
        return [d for i in ids if (d := self.get(i))]
