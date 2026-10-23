"""Заглушка сервиса news_parser (/api/v1) поверх mock_data/news/feed — для проверки режима news.source: api без БД.

Запуск: python scripts/fake_news_api.py [--port 8001]. Даты сдвигаются так, чтобы последняя статья была «сегодня».
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query

FEED = Path(__file__).resolve().parents[1] / "mock_data" / "news" / "feed"


def _load(shift_days: float = 0.0) -> list[dict]:
    out = []
    for p in sorted(FEED.glob("[0-9]*.json")):
        a = json.loads(p.read_text(encoding="utf-8"))
        h = a["header"]
        pub = datetime.fromisoformat(a["published_at"]) + timedelta(days=shift_days)
        out.append({
            "id": int(a["id"]), "ref": f"article:{a['id']}", "event_id": a.get("event_id"), "url": a["url"],
            "source": {"id": a["source"], "name": a["source"], "type": a.get("source_type", "media"), "trust": a["trust"]},
            "title": a["title"], "description": h["summary"], "published_at": pub.astimezone(timezone.utc).isoformat(),
            "status": "body_done", "summary": h["summary"], "event_type": h["event_type"],
            "business_relevance": h["business_relevance"],
            "tags": {k: h.get(k, []) for k in ("okved_sections", "okved_codes", "regions", "products_affected",
                                                "trade_countries", "macro_factors", "company_size_relevance", "ownership_relevance")},
            "direction": h["direction"], "horizon": h["horizon"], "header": h, "text": "\n\n".join(a["paragraphs"]),
            "chunks": [{"idx": c["idx"], "text": c["text"], "n_tokens": len(c["text"]) // 4} for c in a["chunks"]],
            "facts": [{"text": f["text"], "quote": f["quote"], "kind": f["kind"], "confidence": 0.9, "chunk_idx": f["chunk_idx"]}
                      for f in a["facts"]],
        })
    return out


def make_app(shift_days: float | None = None) -> FastAPI:
    app = FastAPI()
    base = _load()
    if shift_days is None:
        newest = max(datetime.fromisoformat(i["published_at"]) for i in base)
        shift_days = (datetime.now(timezone.utc) - newest).total_seconds() / 86400
    items = _load(shift_days)

    def strip(it: dict, include: str | None) -> dict:
        inc = {x for x in (include or "facts,numbers").split(",")}
        return {k: v for k, v in it.items() if k not in ("header", "text", "chunks", "facts") or k in inc}

    @app.get("/api/v1/health")
    def health():
        return {"ok": True, "pending_requests": 0}

    @app.get("/api/v1/news")
    def news(limit: int = 20, offset: int = 0, since: str | None = None, include: str | None = None,
             status: str = "body_done"):
        rows = sorted(items, key=lambda x: x["published_at"], reverse=True)
        if since:
            rows = [r for r in rows if datetime.fromisoformat(r["published_at"]) >= datetime.fromisoformat(since)]
        return {"total": len(rows), "limit": limit, "offset": offset,
                "items": [strip(r, include) for r in rows[offset:offset + limit]]}

    @app.get("/api/v1/news/search")
    def search(q: str = Query(..., min_length=2), limit: int = 10, include: str | None = None):
        words = [w.lower() for w in q.split()]
        scored = [(sum(w in (r["title"] + r["text"]).lower() for w in words), r) for r in items]
        scored = sorted([x for x in scored if x[0]], key=lambda x: -x[0])[:limit]
        return {"query": q, "items": [strip(r, include) | {"score": float(s)} for s, r in scored]}

    @app.get("/api/v1/news/{aid}")
    def one(aid: int, include: str | None = None):
        for r in items:
            if r["id"] == aid:
                return strip(r, include or "facts,text,header")
        raise HTTPException(404, "article not found")

    return app


if __name__ == "__main__":
    import argparse

    import uvicorn
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8001)
    uvicorn.run(make_app(), host="127.0.0.1", port=ap.parse_args().port)
