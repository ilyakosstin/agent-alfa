"""API v1: сюжеты (событие + карточка + вектор факторов риска + адресат + инсайты). Читает агент и модуль ../news_rating.

Без персонализации и без LLM: оценка «сюжет × компания» считается потребителем. Строит сюжеты worker (stories.py)."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from .. import db
from ..settings import get_settings

router = APIRouter(prefix="/api/v1", tags=["stories"])


def _conn():
    conn = db.connect(get_settings())
    try:
        yield conn
    finally:
        conn.close()


def _strip(story: dict, embeddings: bool) -> dict:
    if not embeddings:
        story = {**story, "embedding": None, "special_embeddings": []}
    return story


@router.get("/stories")
def stories(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
            since: datetime | None = Query(None, description="story_updated_at >= since (ISO 8601)"),
            status: Literal["new", "developing", "closed"] | None = Query(None),
            analyzed: bool = Query(True, description="только сюжеты с готовым анализом влияния (analyzed_version = card_version)"),
            embeddings: bool = Query(True, description="вложить векторы (нужны потребителю для SPECIAL-канала)"),
            conn=Depends(_conn)):
    """Сюжеты по дате последнего обновления (новые первыми). Поля — модель Story из news_rating."""
    where, params = ["story_json IS NOT NULL"], []
    if analyzed:
        where.append("card_version > 0 AND analyzed_version = card_version")
    if since:
        where.append("story_updated_at >= %s")
        params.append(since)
    if status:
        where.append("story_status = %s")
        params.append(status)
    w = " WHERE " + " AND ".join(where)
    total = conn.execute(f"SELECT count(*) AS c FROM events{w}", params).fetchone()["c"]
    rows = conn.execute(f"SELECT story_json FROM events{w} ORDER BY story_updated_at DESC NULLS LAST, id DESC LIMIT %s OFFSET %s",
                        [*params, limit, offset]).fetchall()
    return {"total": total, "limit": limit, "offset": offset, "order": "story_updated_at desc",
            "items": [_strip(r["story_json"], embeddings) for r in rows]}


@router.get("/stories/{story_id}")
def story(story_id: str, embeddings: bool = Query(True), conn=Depends(_conn)):
    """Сюжет и статьи, из которых он собран (заголовок, издание, дата, ссылка — для перехода к первоисточнику)."""
    r = conn.execute("SELECT id, story_json FROM events WHERE story_id = %s AND story_json IS NOT NULL", (story_id,)).fetchone()
    if not r:
        raise HTTPException(404, "story not found")
    arts = conn.execute("SELECT a.id, a.title, a.url, a.published_at, a.status, s.id AS source_id, s.name AS source_name, s.type AS source_type, "
                        "s.trust AS source_trust FROM articles a JOIN sources s ON s.id = a.source_id WHERE a.event_id = %s "
                        "ORDER BY a.published_at", (r["id"],)).fetchall()
    return {"story": _strip(r["story_json"], embeddings), "event_id": r["id"],
            "articles": [dict(a) | {"ref": f"article:{a['id']}"} for a in arts]}
