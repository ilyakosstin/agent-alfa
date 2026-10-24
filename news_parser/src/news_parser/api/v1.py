"""Публичный API v1 для других сервисов (агента): последние новости и разбор URL по запросу.

Без ранжирования под клиента и без LLM: новости отдаются по дате публикации; поиск — full-text и/или локальные эмбеддинги. `business_relevance` — общая оценка
из header (не персональная), ранжирование под клиента — на стороне потребителя.
"""
from __future__ import annotations

import asyncio
import hmac
import os
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from .. import db
from ..embeddings import Embedder
from ..http import BlockedAddress, FetchError, ensure_public
from ..settings import Settings, get_settings
from ..source_classes import classes, facts_only
from ..urls import canonicalize, same_site

router = APIRouter(prefix="/api/v1", tags=["v1"])

DONE = {"body_done"}
PARTIAL = {"header_done"}                     # header есть, body не делался (низкая релевантность) или ещё не готов
INCLUDE_ALL = {"facts", "numbers", "text", "chunks", "header"}
# Документ для полнотекстового поиска: заголовок важнее текста
TSV = ("(setweight(to_tsvector('russian', coalesce(a.title, '')), 'A') || "
       "setweight(to_tsvector('russian', coalesce(a.header_json->>'summary', '')), 'B') || "
       "setweight(to_tsvector('russian', coalesce(a.text, '')), 'C'))")


def _settings() -> Settings:
    return get_settings()


def _conn():
    conn = db.connect(get_settings())
    try:
        yield conn
    finally:
        conn.close()


def require_token(authorization: str | None = Header(None)) -> None:
    """Если задан PARSER_API_TOKEN — POST /parse требует `Authorization: Bearer <token>` (тратит бюджет LLM)."""
    token = os.environ.get("PARSER_API_TOKEN", "")
    if not token:
        return
    got = (authorization or "").removeprefix("Bearer ").strip()
    if not hmac.compare_digest(got, token):
        raise HTTPException(401, "invalid or missing bearer token")


# --- сериализация ----------------------------------------------------------------

ITEM_SQL = """
SELECT a.id, a.url, a.url_canonical, a.title, a.description, a.published_at, a.published_at_source, a.fetched_at,
       a.status, a.event_type, a.business_relevance, a.header_json, a.text, a.error, a.duplicate_of, a.attempts,
       a.priority, a.requested_at, a.rubric, a.event_id, s.id AS source_id, s.name AS source_name, s.type AS source_type,
       s.credibility_class AS source_class, ev.story_id
FROM articles a JOIN sources s ON s.id = a.source_id LEFT JOIN events ev ON ev.id = a.event_id
"""


def _source(r: dict) -> dict:
    """Источник статьи: класс достоверности вместо веса — взятые источники равноправны."""
    cls = r["source_class"]
    return {"id": r["source_id"], "name": r["source_name"], "type": r["source_type"], "class": cls,
            "class_name": classes(get_settings()).get(str(cls), {}).get("name")}


def serialize(conn, rows: list[dict], include: set[str]) -> list[dict]:
    ids = [r["id"] for r in rows]
    facts: dict[int, list] = {}
    numbers: dict[int, list] = {}
    chunks: dict[int, list] = {}
    if ids and "facts" in include:
        # у профессиональной аналитики (класс 4) берутся только факты, без оценок и прогнозов
        only = {r["id"] for r in rows if facts_only(r["source_class"], get_settings())}
        for f in conn.execute("SELECT f.article_id, f.text, f.quote, f.kind, f.confidence, c.idx AS chunk_idx FROM facts f "
                              "LEFT JOIN chunks c ON c.id = f.chunk_id WHERE f.article_id = ANY(%s) ORDER BY f.id", (ids,)):
            if f["article_id"] in only and f["kind"] != "fact":
                continue
            facts.setdefault(f.pop("article_id"), []).append(f)
    if ids and "numbers" in include:
        for n in conn.execute("SELECT n.article_id, n.metric, n.value, n.unit, n.date, n.period, n.quote, "
                              "c.idx AS chunk_idx FROM numbers n LEFT JOIN chunks c ON c.id = n.chunk_id "
                              "WHERE n.article_id = ANY(%s) ORDER BY n.id", (ids,)):
            numbers.setdefault(n.pop("article_id"), []).append(n)
    if ids and "chunks" in include:
        for c in conn.execute("SELECT article_id, idx, text, n_tokens FROM chunks WHERE article_id = ANY(%s) "
                              "ORDER BY article_id, idx", (ids,)):
            chunks.setdefault(c.pop("article_id"), []).append(c)
    out = []
    for r in rows:
        h = r["header_json"] or {}
        item: dict[str, Any] = {
            "id": r["id"],
            "ref": f"article:{r['id']}",
            "story_id": r.get("story_id"),            # сюжет события (карточка и анализ: GET /stories/{story_id})
            "event_id": r["event_id"],               # событие (склейка статей, events.py); подробности — GET /events/{id}
            "url": r["url"],
            "source": _source(r),
            "is_alfa_analytics": r["source_type"] == "alfa_analytics",
            "title": r["title"],
            "description": r["description"],
            "published_at": r["published_at"],
            "published_at_source": r["published_at_source"],
            "fetched_at": r["fetched_at"],
            "status": r["status"],
            "summary": h.get("summary"),
            "event_type": r["event_type"],
            "business_relevance": r["business_relevance"],
            "tags": {k: h.get(k, []) for k in ("okved_sections", "okved_codes", "regions", "products_affected",
                                                "trade_countries", "macro_factors", "company_size_relevance",
                                                "ownership_relevance")},
            "direction": h.get("direction"),
            "horizon": h.get("horizon"),
            "entities": h.get("entities", []),
            "claims_vs_opinions": h.get("claims_vs_opinions"),
            "key_facts": h.get("facts", []),
        }
        if "header" in include:
            item["header"] = h or None
        if "facts" in include:
            item["facts"] = facts.get(r["id"], [])
        if "numbers" in include:
            item["numbers"] = numbers.get(r["id"], [])
        if "chunks" in include:
            item["chunks"] = chunks.get(r["id"], [])
        if "text" in include:
            item["text"] = r["text"]
        out.append(item)
    return out


def _include(include: str | None, default: set[str]) -> set[str]:
    if include is None:
        return default
    got = {x.strip() for x in include.split(",") if x.strip()}
    bad = got - INCLUDE_ALL
    if bad:
        raise HTTPException(422, f"unknown include: {', '.join(sorted(bad))}; allowed: {', '.join(sorted(INCLUDE_ALL))}")
    return got


# --- новости -----------------------------------------------------------------------

def _tag_filters(where: list[str], params: list, okved, product, region, macro_factor, event_type, min_relevance) -> None:
    if okved:
        # секция (F) или код ОКВЭД (41.20 — совпадение по префиксу); ALL в статье подходит всем
        where.append("(a.header_json->'okved_sections' ?| %s OR EXISTS (SELECT 1 FROM "
                     "jsonb_array_elements_text(a.header_json->'okved_codes') c WHERE c = %s OR c LIKE %s OR %s LIKE c || '.%%'))")
        params += [[okved, "ALL"], okved, okved + ".%", okved]
    for col, val in (("products_affected", product), ("regions", region), ("macro_factors", macro_factor)):
        if val:
            where.append(f"a.header_json->'{col}' ?| %s")
            params.append(val.split(","))
    if event_type:
        where.append("a.event_type = ANY(%s)")
        params.append(event_type.split(","))
    if min_relevance is not None:
        where.append("coalesce(a.business_relevance, 0) >= %s")
        params.append(min_relevance)


ORDER = {"published_at": "a.published_at DESC NULLS LAST, a.id DESC",
         "business_relevance": "a.business_relevance DESC NULLS LAST, a.published_at DESC NULLS LAST, a.id DESC"}


@router.get("/news")
def news(limit: int = Query(20, ge=1, le=200),
         offset: int = Query(0, ge=0),
         since: datetime | None = Query(None, description="published_at >= since (ISO 8601)"),
         until: datetime | None = Query(None, description="published_at < until"),
         source: str | None = Query(None, description="id источников через запятую"),
         type: str | None = Query(None, description="типы источников через запятую, например alfa_analytics"),
         status: str = Query("body_done", description="body_done | header_done | body_done,header_done"),
         okved: str | None = Query(None, description="секция (F) или код ОКВЭД (41.20); статьи с ALL тоже подходят"),
         product: str | None = Query(None, description="коды products_affected через запятую (любой из)"),
         region: str | None = Query(None, description="регионы через запятую (любой из), RU — вся страна"),
         macro_factor: str | None = Query(None, description="коды macro_factors через запятую (любой из)"),
         event_type: str | None = Query(None, description="коды event_type через запятую"),
         min_relevance: float | None = Query(None, ge=0, le=1, description="порог общей business_relevance"),
         sort: Literal["published_at", "business_relevance"] = Query(
             "published_at", description="business_relevance — общая оценка из header, не персональная"),
         include: str | None = Query(None, description="facts,numbers,text,chunks,header (по умолчанию facts,numbers)"),
         conn=Depends(_conn)):
    """Обработанные статьи по дате публикации (новые первыми) с фильтрами по тегам. Без персонального ранжирования.
    Только источники не ниже порога достоверности (`sources.min_trust`)."""
    statuses = [s.strip() for s in status.split(",") if s.strip()]
    if not set(statuses) <= DONE | PARTIAL:
        raise HTTPException(422, "status must be body_done and/or header_done")
    where, params = ["a.status = ANY(%s)", "a.duplicate_of IS NULL", "s.enabled"], [statuses]
    _tag_filters(where, params, okved, product, region, macro_factor, event_type, min_relevance)
    if since:
        where.append("a.published_at >= %s")
        params.append(since)
    if until:
        where.append("a.published_at < %s")
        params.append(until)
    if source:
        where.append("s.id = ANY(%s)")
        params.append(source.split(","))
    if type:
        where.append("s.type = ANY(%s)")
        params.append(type.split(","))
    w = " WHERE " + " AND ".join(where)
    total = conn.execute(f"SELECT count(*) AS c FROM articles a JOIN sources s ON s.id = a.source_id{w}", params).fetchone()["c"]
    rows = conn.execute(f"{ITEM_SQL}{w} ORDER BY {ORDER[sort]} LIMIT %s OFFSET %s",
                        [*params, limit, offset]).fetchall()
    return {"total": total, "limit": limit, "offset": offset, "order": f"{sort} desc",
            "items": serialize(conn, rows, _include(include, {"facts", "numbers"}))}


@lru_cache(maxsize=1)
def _embedder() -> Embedder:
    return Embedder(get_settings())         # provider local не требует LLM-клиента; api — вне бюджета не вызывается


def _fts_ids(conn, q: str, where: list[str], params: list, n: int) -> list[tuple[int, float]]:
    """websearch-синтаксис (все слова); если ничего не нашлось — любое из слов запроса (OR)."""
    out: list[tuple[int, float]] = []
    for tsq in ("websearch_to_tsquery('russian', %s)",
                "replace(plainto_tsquery('russian', %s)::text, ' & ', ' | ')::tsquery"):
        sql = (f"SELECT a.id, ts_rank({TSV}, {tsq}) AS score FROM articles a "
               f"JOIN sources s ON s.id = a.source_id WHERE {' AND '.join(where)} "
               f"AND {TSV} @@ {tsq} ORDER BY score DESC LIMIT %s")
        out = [(r["id"], float(r["score"])) for r in conn.execute(sql, [q, *params, q, n]).fetchall()]
        if out:
            break
    return out


def _semantic_ids(conn, vec: list[float], where: list[str], params: list, n: int) -> list[tuple[int, float]]:
    """Косинусная близость запроса к заголовку+summary статьи и к её лучшему чанку (берётся максимум)."""
    v = db.to_vector(vec)
    sql = (f"WITH ch AS (SELECT article_id, min(embedding <=> %s::vector) AS d FROM chunks "
           f"WHERE embedding IS NOT NULL GROUP BY article_id) "
           f"SELECT a.id, 1 - least(coalesce(a.embedding <=> %s::vector, 2), coalesce(ch.d, 2)) AS sim "
           f"FROM articles a JOIN sources s ON s.id = a.source_id LEFT JOIN ch ON ch.article_id = a.id "
           f"WHERE {' AND '.join(where)} AND (a.embedding IS NOT NULL OR ch.d IS NOT NULL) "
           f"ORDER BY sim DESC LIMIT %s")
    return [(r["id"], float(r["sim"])) for r in conn.execute(sql, [v, v, *params, n]).fetchall()]


@router.get("/news/search")
def news_search(q: str = Query(..., min_length=2, description="запрос: «поставки зерна», «маркировка»"),
                since: datetime | None = None, limit: int = Query(10, ge=1, le=50),
                type: str | None = Query(None, description="типы источников через запятую"),
                mode: Literal["hybrid", "fts", "semantic"] = Query(
                    "hybrid", description="fts — полнотекстовый; semantic — по эмбеддингам; hybrid — оба через RRF"),
                include: str | None = Query(None), conn=Depends(_conn)):
    """Поиск: PostgreSQL full-text (русская морфология; заголовок, summary, текст) и/или векторный по эмбеддингам
    статей и чанков. Без эмбеддингов (`embeddings.provider: none` или модель недоступна) — только full-text."""
    where, params = ["a.status = ANY(%s)", "a.duplicate_of IS NULL", "s.enabled"], [list(DONE | PARTIAL)]
    if since:
        where.append("a.published_at >= %s")
        params.append(since)
    if type:
        where.append("s.type = ANY(%s)")
        params.append(type.split(","))
    n = max(limit * 3, 30)
    rankings: dict[str, list[tuple[int, float]]] = {}
    if mode in ("fts", "hybrid"):
        rankings["fts"] = _fts_ids(conn, q, where, params, n)
    vec = _embedder().embed_one(q, kind="query", stage="search") if mode in ("semantic", "hybrid") else None
    if vec is not None:
        rankings["semantic"] = _semantic_ids(conn, vec, where, params, n)
    used = "hybrid" if len(rankings) == 2 else next(iter(rankings), "fts")
    if len(rankings) == 1:
        ordered = next(iter(rankings.values()))
    else:                                   # Reciprocal Rank Fusion
        fused: dict[int, float] = {}
        for ranked in rankings.values():
            for rank, (aid, _) in enumerate(ranked):
                fused[aid] = fused.get(aid, 0.0) + 1.0 / (60 + rank + 1)
        ordered = sorted(fused.items(), key=lambda x: -x[1])
    ordered = ordered[:limit]
    by_id = {r["id"]: r for r in conn.execute(f"{ITEM_SQL} WHERE a.id = ANY(%s)", ([a for a, _ in ordered],)).fetchall()}
    rows = [by_id[a] for a, _ in ordered if a in by_id]
    items = serialize(conn, rows, _include(include, set()))
    pos = {name: {aid: (i, sc) for i, (aid, sc) in enumerate(r)} for name, r in rankings.items()}
    for it, (aid, score) in zip(items, [(a, sc) for a, sc in ordered if a in by_id]):
        it["score"] = round(score, 4)
        it["match"] = {name: {"rank": p[aid][0] + 1, "score": round(p[aid][1], 4)} for name, p in pos.items() if aid in p}
    return {"query": q, "mode": used, "items": items}


@router.get("/news/{article_id}")
def news_item(article_id: int, include: str | None = Query(None), conn=Depends(_conn)):
    rows = conn.execute(f"{ITEM_SQL} WHERE a.id = %s", (article_id,)).fetchall()
    if not rows:
        raise HTTPException(404, "article not found")
    return serialize(conn, rows, _include(include, {"facts", "numbers", "text", "header"}))[0]


@router.get("/events/{event_id}")
def event(event_id: int, conn=Depends(_conn)):
    """Событие: первоисточник, число источников и все статьи, склеенные в него."""
    from ..events import event_info

    info = event_info(conn, event_id)
    if info is None:
        raise HTTPException(404, "event not found")
    return info


# --- разбор URL по запросу ----------------------------------------------------------

class ParseRequest(BaseModel):
    url: str = Field(..., description="http(s) URL статьи")
    wait_sec: int = Field(0, ge=0, le=180, description="0 — сразу вернуть job; >0 — ждать результат до N секунд")


class ParseJob(BaseModel):
    job_id: int
    state: Literal["queued", "processing", "done", "failed"]
    article_status: str
    url: str
    error: str | None = None
    article: dict | None = None


def _resolve(conn, article_id: int) -> dict:
    """Строка заявки; для дублей — исходная статья (её тоже переводим в приоритет)."""
    row = conn.execute(f"{ITEM_SQL} WHERE a.id = %s", (article_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "job not found")
    seen = {row["id"]}
    while row["duplicate_of"] and row["duplicate_of"] not in seen:
        orig = conn.execute(f"{ITEM_SQL} WHERE a.id = %s", (row["duplicate_of"],)).fetchone()
        if orig is None:
            break
        _prioritize(conn, orig)
        row = conn.execute(f"{ITEM_SQL} WHERE a.id = %s", (orig["id"],)).fetchone()
        seen.add(row["id"])
    return row


def _prioritize(conn, row: dict) -> None:
    """Поднять существующую статью в приоритет; отсеянную или старую — вернуть в обработку."""
    if row["status"] in DONE:
        return
    status = row["status"]
    if status in ("filtered_out", "too_old"):
        status = "extracted"
    conn.execute("UPDATE articles SET priority = greatest(priority, 1), requested_at = coalesce(requested_at, now()), "
                 "status = %s, attempts = CASE WHEN status LIKE 'failed_%%' THEN 0 ELSE attempts END, "
                 "updated_at = now() WHERE id = %s", (status, row["id"]))


def _job(conn, job_id: int, settings: Settings) -> ParseJob:
    row = _resolve(conn, job_id)
    st = row["status"]
    max_attempts = settings.cfg.pipeline.max_attempts
    if st in DONE:
        state = "done"
    elif st.startswith("failed_") and row["attempts"] >= max_attempts:
        # body упал окончательно, но header есть — отдаём что есть
        state = "done" if st == "failed_body" and row["header_json"] else "failed"
    elif st == "discovered":
        state = "queued"
    else:
        state = "processing"
    article = serialize(conn, [row], {"facts", "numbers", "text", "header"})[0] if state == "done" else None
    return ParseJob(job_id=job_id, state=state, article_status=st, url=row["url"],
                    error=row["error"] if state == "failed" else None, article=article)


def _source_for(conn, url: str) -> str:
    for s in conn.execute("SELECT id, homepage FROM sources WHERE type NOT IN ('alfa_analytics', 'external')"):
        if same_site(url, s["homepage"]):
            return s["id"]
    return "external"


async def _wait(job_id: int, wait_sec: int, settings: Settings) -> ParseJob:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + wait_sec
    while True:
        def check():
            with db.connect(settings) as c:
                return _job(c, job_id, settings)
        job = await run_in_threadpool(check)
        if job.state in ("done", "failed") or loop.time() >= deadline:
            return job
        await asyncio.sleep(1.0)


@router.post("/parse", response_model=ParseJob, dependencies=[Depends(require_token)])
async def parse(req: ParseRequest, settings: Settings = Depends(_settings)):
    """Разобрать статью по URL. Обработку делает worker (вне очереди, все стадии сразу); API только ставит заявку.

    Ответ сразу (`wait_sec=0`) — `state: queued`, дальше опрашивать `GET /api/v1/parse/{job_id}`.
    С `wait_sec>0` API ждёт результат до N секунд (обычно 20–60 с: скачивание + две LLM-стадии).
    Уже обработанный URL возвращается сразу со `state: done`.
    """
    url = req.url.strip()
    if not url.lower().startswith(("http://", "https://")):
        raise HTTPException(422, "url must start with http:// or https://")
    if settings.cfg.http.block_private_networks:
        try:
            await run_in_threadpool(ensure_public, url)
        except BlockedAddress as e:
            raise HTTPException(422, str(e))
        except FetchError as e:
            raise HTTPException(422, f"cannot resolve host: {e}")
    canonical = canonicalize(url, settings.cfg.urls.strip_params)

    def enqueue() -> int:
        with db.connect(settings) as conn:
            row = conn.execute(f"{ITEM_SQL} WHERE a.url_canonical = %s", (canonical,)).fetchone()
            if row:
                _prioritize(conn, row)
                return row["id"]
            row = conn.execute(
                "INSERT INTO articles (source_id, url, url_canonical, discovery_method, status, priority, requested_at) "
                "VALUES (%s, %s, %s, 'api', 'discovered', 1, now()) "
                "ON CONFLICT (url_canonical) DO UPDATE SET priority = 1 RETURNING id",
                (_source_for(conn, url), url, canonical)).fetchone()
            return row["id"]

    job_id = await run_in_threadpool(enqueue)
    return await _wait(job_id, req.wait_sec, settings)


@router.get("/parse/{job_id}", response_model=ParseJob)
def parse_status(job_id: int, settings: Settings = Depends(_settings), conn=Depends(_conn)):
    return _job(conn, job_id, settings)


@router.get("/sources")
def v1_sources(conn=Depends(_conn), settings: Settings = Depends(_settings)):
    """Взятые источники (не ниже порога достоверности) с классом — для раздела «на чём основан вывод»."""
    names = classes(settings)
    rows = conn.execute("SELECT id, name, description, homepage, type, credibility_class FROM sources WHERE enabled "
                        "ORDER BY credibility_class, type, id").fetchall()
    return [{k: r[k] for k in ("id", "name", "description", "homepage", "type")}
            | {"class": r["credibility_class"], "class_name": names.get(str(r["credibility_class"]), {}).get("name")}
            for r in rows]


@router.get("/sources/classes")
def v1_source_classes(settings: Settings = Depends(_settings)):
    """Классы достоверности: какие берутся (`taken`), почему; у `facts_only` — только факты, без оценок и прогнозов."""
    return [{"class": k, "name": v["name"], "examples": v.get("examples"), "why": v.get("why"),
             "taken": float(v["trust"]) >= settings.cfg.sources.min_trust, "facts_only": bool(v.get("facts_only"))}
            for k, v in classes(settings).items()]


@router.get("/health")
def v1_health(conn=Depends(_conn)):
    pending = conn.execute("SELECT count(*) AS c FROM articles WHERE priority > 0 AND status = 'discovered'").fetchone()["c"]
    last = conn.execute("SELECT max(updated_at) AS t FROM articles").fetchone()["t"]
    return {"ok": True, "pending_requests": pending, "last_article_update": last,
            "now": datetime.now(timezone.utc)}
