"""FastAPI для дашборда — только чтение (SPEC §14.1, контракт — docs/api.md)."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from typing import Any, Iterator

import yaml
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from .. import __version__, db
from ..http import decode
from ..llm.budget import day_start
from ..settings import Settings, get_settings
from ..textnorm import find_span

app = FastAPI(title="news_parser API", version=__version__,
              description="Только чтение: статьи, источники, статистика, расход LLM. См. docs/api.md.")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST"], allow_headers=["*"])

FAILED = ["failed_fetch", "failed_extraction", "failed_header", "failed_body"]
DUPLICATES = ["duplicate_url", "duplicate_exact"]
PASSED_FILTER = ["prefiltered", "header_done", "body_done", "failed_header", "failed_body"]


def get_conn() -> Iterator[Any]:
    conn = db.connect(get_settings())
    try:
        yield conn
    finally:
        conn.close()


def settings_dep() -> Settings:
    return get_settings()


def _since(days: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=days)


def _rows(conn, sql: str, params: tuple | list = ()) -> list[dict]:
    return conn.execute(sql, params).fetchall()


def _one(conn, sql: str, params: tuple | list = ()) -> dict:
    return conn.execute(sql, params).fetchone() or {}


def _share(a: float | None, b: float | None) -> float | None:
    return round(float(a) / float(b), 4) if a is not None and b else None


@app.get("/api/health")
def health(conn=Depends(get_conn)):
    ok = bool(_one(conn, "SELECT 1 AS ok").get("ok"))
    return {"ok": ok, "db": ok, "version": __version__}


# --- stats -------------------------------------------------------------------

def _tag_counts(conn, field: str, since: datetime) -> list[dict]:
    return _rows(conn,
                 f"SELECT v AS code, count(*) AS count FROM articles a, jsonb_array_elements_text(a.header_json->'{field}') v "
                 "WHERE a.header_json IS NOT NULL AND coalesce(a.published_at, a.created_at) >= %s "
                 "GROUP BY v ORDER BY count DESC", (since,))


@app.get("/api/stats")
def stats(days: int = Query(7, ge=1, le=365), conn=Depends(get_conn), settings: Settings = Depends(settings_dep)):
    since = _since(days)
    ts = "coalesce(a.published_at, a.created_at)"
    by_status = {r["status"]: r["count"] for r in _rows(
        conn, f"SELECT status, count(*) AS count FROM articles a WHERE {ts} >= %s GROUP BY status", (since,))}
    total = sum(by_status.values())

    def cnt(statuses: list[str]) -> int:
        return sum(by_status.get(s, 0) for s in statuses)

    last_24h = _one(conn, f"SELECT count(*) AS c FROM articles a WHERE {ts} >= %s", (_since(1),))["c"]
    by_source = _rows(conn, f"SELECT s.id AS source_id, s.name, count(a.id) AS count FROM sources s "
                            f"LEFT JOIN articles a ON a.source_id = s.id AND {ts} >= %s "
                            "GROUP BY s.id, s.name ORDER BY count DESC", (since,))
    day_rows = _rows(conn, f"SELECT ({ts} AT TIME ZONE 'UTC')::date AS day, status, count(*) AS count FROM articles a "
                           f"WHERE {ts} >= %s GROUP BY 1, 2 ORDER BY 1", (since,))
    by_day: dict[str, dict[str, int]] = {}
    for r in day_rows:
        by_day.setdefault(r["day"].isoformat(), {})[r["status"]] = r["count"]
    by_event_type = _rows(conn, f"SELECT event_type AS code, count(*) AS count FROM articles a "
                                f"WHERE event_type IS NOT NULL AND {ts} >= %s GROUP BY 1 ORDER BY 2 DESC", (since,))
    hist = {r["b"]: r["count"] for r in _rows(
        conn, f"SELECT least(floor(business_relevance * 10), 9)::int AS b, count(*) AS count FROM articles a "
              f"WHERE business_relevance IS NOT NULL AND {ts} >= %s GROUP BY 1", (since,))}

    # --- метрики качества (SPEC §15)
    src = _one(conn, "SELECT count(*) AS n, count(*) FILTER (WHERE last_ok_at >= %s) AS ok FROM sources "
                     "WHERE enabled AND type NOT IN ('alfa_analytics', 'external')", (_since(1),))
    delay = _one(conn, f"SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM fetched_at - published_at)) "
                       f"AS d FROM articles a WHERE fetched_at IS NOT NULL AND published_at IS NOT NULL "
                       f"AND published_at_source NOT IN ('unknown') AND discovery_method <> 'file' AND {ts} >= %s", (since,))
    ext = _one(conn, f"SELECT count(*) FILTER (WHERE raw_page_id IS NOT NULL) AS fetched, "
                     f"count(*) FILTER (WHERE status = 'failed_extraction') AS failed, "
                     f"count(*) FILTER (WHERE text IS NOT NULL) AS with_text, "
                     f"count(*) FILTER (WHERE extraction_method = 'llm_fallback') AS fallback "
                     f"FROM articles a WHERE {ts} >= %s", (since,))
    reasons = _rows(conn, f"SELECT split_part(filter_reason, ':', 1) AS reason, count(*) AS count FROM articles a "
                          f"WHERE status = 'filtered_out' AND {ts} >= %s GROUP BY 1 ORDER BY 2 DESC", (since,))
    quotes = _one(conn, f"SELECT sum(header_quotes_total) AS ht, sum(header_quote_misses) AS hm, "
                        f"sum(body_quotes_total) AS bt, sum(body_quote_misses) AS bm FROM articles a WHERE {ts} >= %s",
                  (since,))
    cost = _one(conn, f"SELECT count(DISTINCT a.id) AS n, coalesce(sum(c.cost_rub), 0) AS cost, "
                      f"coalesce(sum(c.tokens_in + c.tokens_out), 0) AS tokens FROM articles a "
                      f"LEFT JOIN llm_calls c ON c.article_id = a.id WHERE a.status = 'body_done' AND {ts} >= %s", (since,))
    passed, dropped = cnt(PASSED_FILTER), by_status.get("filtered_out", 0)
    metrics_path = settings.path(settings.cfg.relevance.metrics_path)
    clf_metrics = json.loads(metrics_path.read_text("utf-8")) if metrics_path.is_file() else None

    return {
        "days": days,
        "totals": {"articles": total, "last_24h": last_24h, "prefiltered": passed,
                   "header_done": cnt(["header_done", "body_done", "failed_body"]), "body_done": by_status.get("body_done", 0),
                   "filtered_out": dropped, "failed": cnt(FAILED), "duplicates": cnt(DUPLICATES)},
        "by_status": by_status,
        "by_source": by_source,
        "by_day": [{"day": d, "by_status": s} for d, s in sorted(by_day.items())],
        "by_event_type": by_event_type,
        "by_okved_section": _tag_counts(conn, "okved_sections", since),
        "by_product": _tag_counts(conn, "products_affected", since),
        "relevance_histogram": [{"bin": round(b / 10, 1), "count": hist.get(b, 0)} for b in range(10)],
        "quality": {
            "discovery_ok_share_24h": _share(src.get("ok"), src.get("n")),
            "median_delay_sec": round(delay["d"]) if delay.get("d") is not None else None,
            "failed_extraction_share": _share(ext.get("failed"), ext.get("fetched")),
            "llm_fallback_share": _share(ext.get("fallback"), ext.get("with_text")),
            "filtered_out_share": _share(dropped, dropped + passed),
            "filter_reasons": reasons,
            "duplicate_share": _share(cnt(DUPLICATES), total),
            "header_quote_hit_rate": (1 - _share(quotes.get("hm") or 0, quotes.get("ht"))) if quotes.get("ht") else None,
            "body_quote_hit_rate": (1 - _share(quotes.get("bm") or 0, quotes.get("bt"))) if quotes.get("bt") else None,
            "cost_rub_per_body_article": _share(cost.get("cost"), cost.get("n")),
            "tokens_per_body_article": _share(cost.get("tokens"), cost.get("n")),
            "classifier_metrics": clf_metrics,
        },
    }


# --- sources -------------------------------------------------------------------

@app.get("/api/sources")
def sources(conn=Depends(get_conn)):
    rows = _rows(conn, "SELECT s.*, (SELECT count(*) FROM articles a WHERE a.source_id = s.id AND a.created_at >= %s) "
                       "AS articles_24h FROM sources s ORDER BY s.type, s.id", (_since(1),))
    now = datetime.now(timezone.utc)
    out = []
    for r in rows:
        stale = r["enabled"] and r["type"] not in ("alfa_analytics", "external") and (
            r["last_ok_at"] is None or now - r["last_ok_at"] > timedelta(minutes=2 * r["poll_interval_min"]))
        out.append({k: r[k] for k in ("id", "name", "description", "homepage", "type", "credibility_class", "trust", "enabled",
                                      "poll_interval_min", "last_polled_at", "last_ok_at", "last_error", "articles_24h")}
                   | {"discovery_method": (r["extractor_config"] or {}).get("discovery_method"), "stale": bool(stale),
                      "extractor_config": r["extractor_config"]})
    return out


# --- articles ------------------------------------------------------------------

LIST_SQL = """
SELECT a.id, a.source_id, s.name AS source_name, s.type AS source_type, a.url, a.title, a.description, a.rubric,
       a.published_at, a.fetched_at, a.status, a.event_type, a.business_relevance, a.filter_reason,
       a.header_json->'okved_sections' AS okved_sections, a.header_json->'products_affected' AS products_affected,
       a.header_json->'regions' AS regions, a.header_json->>'direction' AS direction,
       a.header_json->>'summary' AS summary,
       (SELECT count(*) FROM facts f WHERE f.article_id = a.id) AS n_facts,
       (SELECT count(*) FROM numbers n WHERE n.article_id = a.id) AS n_numbers
FROM articles a JOIN sources s ON s.id = a.source_id
"""


def _list_item(r: dict) -> dict:
    for k in ("okved_sections", "products_affected", "regions"):
        r[k] = r[k] or []
    return r


@app.get("/api/articles")
def articles(status: str | None = None, source: str | None = None, type: str | None = None,
             event_type: str | None = None, okved: str | None = None, product: str | None = None,
             region: str | None = None, min_relevance: float | None = None, q: str | None = None,
             from_: date | None = Query(None, alias="from"), to: date | None = None,
             sort: str = Query("published_at", pattern="^(published_at|relevance)$"),
             page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200), conn=Depends(get_conn)):
    where, params = [], []
    for col, val in (("a.status", status), ("a.source_id", source), ("s.type", type), ("a.event_type", event_type)):
        if val:
            vals = val.split(",")
            where.append(f"{col} = ANY(%s)")
            params.append(vals)
    if okved:
        where.append("(a.header_json->'okved_sections' ? %s OR a.header_json->'okved_codes' ? %s "
                     "OR EXISTS (SELECT 1 FROM jsonb_array_elements_text(a.header_json->'okved_codes') c WHERE c LIKE %s))")
        params += [okved, okved, okved + ".%"]
    if product:
        where.append("a.header_json->'products_affected' ? %s")
        params.append(product)
    if region:
        where.append("a.header_json->'regions' ? %s")
        params.append(region)
    if min_relevance is not None:
        where.append("a.business_relevance >= %s")
        params.append(min_relevance)
    if q:
        where.append("(a.title ILIKE %s OR a.feed_title ILIKE %s)")
        params += [f"%{q}%", f"%{q}%"]
    if from_:
        where.append("a.published_at >= %s")
        params.append(datetime.combine(from_, datetime.min.time(), tzinfo=timezone.utc))
    if to:
        where.append("a.published_at < %s")
        params.append(datetime.combine(to + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc))
    w = (" WHERE " + " AND ".join(where)) if where else ""
    order = ("a.business_relevance DESC NULLS LAST, a.published_at DESC NULLS LAST" if sort == "relevance"
             else "a.published_at DESC NULLS LAST, a.id DESC")
    total = _one(conn, f"SELECT count(*) AS c FROM articles a JOIN sources s ON s.id = a.source_id{w}", params)["c"]
    rows = _rows(conn, f"{LIST_SQL}{w} ORDER BY {order} LIMIT %s OFFSET %s", [*params, page_size, (page - 1) * page_size])
    return {"total": total, "page": page, "page_size": page_size, "items": [_list_item(r) for r in rows]}


def _span(quote: str, text: str) -> dict:
    sp = find_span(quote, text) if text else None
    return {"start": sp[0], "end": sp[1]} if sp else {"start": None, "end": None}


@app.get("/api/articles/{article_id}")
def article(article_id: int, conn=Depends(get_conn)):
    rows = _rows(conn, f"{LIST_SQL} WHERE a.id = %s", (article_id,))
    if not rows:
        raise HTTPException(404, "article not found")
    item = _list_item(rows[0])
    full = _one(conn, "SELECT published_at_source, discovery_method, extraction_method, prefilter_score, error, "
                      "duplicate_of, meta_json, header_json, text, paragraphs, feed_title, raw_page_id, "
                      "header_quotes_total, header_quote_misses, body_quotes_total, body_quote_misses "
                      "FROM articles WHERE id = %s", (article_id,))
    text = full.get("text") or ""
    chunks = _rows(conn, "SELECT id, idx, text, n_tokens FROM chunks WHERE article_id = %s ORDER BY idx", (article_id,))
    facts = _rows(conn, "SELECT f.id, f.chunk_id, c.idx AS chunk_idx, f.text, f.quote, f.kind, f.confidence "
                        "FROM facts f LEFT JOIN chunks c ON c.id = f.chunk_id WHERE f.article_id = %s ORDER BY f.id",
                  (article_id,))
    numbers = _rows(conn, "SELECT n.id, n.chunk_id, c.idx AS chunk_idx, n.metric, n.value, n.unit, n.date, n.period, "
                          "n.quote FROM numbers n LEFT JOIN chunks c ON c.id = n.chunk_id WHERE n.article_id = %s "
                          "ORDER BY n.id", (article_id,))
    header = full.pop("header_json", None)
    has_raw = full.pop("raw_page_id", None) is not None
    return item | full | {
        "header": header,
        "has_raw": has_raw,
        "paragraphs": full.get("paragraphs") or [],
        "chunks": chunks,
        "facts": [f | _span(f["quote"], text) for f in facts],
        "numbers": [n | _span(n["quote"], text) for n in numbers],
        "header_facts": [f | _span(f.get("quote", ""), text) for f in ((header or {}).get("facts") or [])],
    }


@app.get("/api/articles/{article_id}/raw")
def article_raw(article_id: int, conn=Depends(get_conn)):
    row = _one(conn, "SELECT raw_page_id FROM articles WHERE id = %s", (article_id,))
    loaded = db.load_raw_page(conn, row["raw_page_id"]) if row.get("raw_page_id") else None
    if not loaded:
        raise HTTPException(404, "raw page not found")
    body, ctype = loaded
    headers = _one(conn, "SELECT headers FROM raw_pages WHERE id = %s", (row["raw_page_id"],)).get("headers") or {}
    text = decode(body, headers.get("content-type")) if ctype == "text/html" else body.decode("utf-8", "replace")
    # Сырой HTML отдаём как текст-источник с запретом исполнения скриптов в браузере
    return Response(text, media_type=f"{ctype}; charset=utf-8",
                    headers={"Content-Security-Policy": "sandbox; default-src 'none'; img-src * data:; style-src 'unsafe-inline' *"})


# --- llm usage -----------------------------------------------------------------

@app.get("/api/llm-usage")
def llm_usage(days: int = Query(7, ge=1, le=365), conn=Depends(get_conn), settings: Settings = Depends(settings_dep)):
    cfg = settings.cfg.llm
    since = _since(days)
    tz = cfg.budget_timezone
    agg = ("count(*) AS calls, coalesce(sum(tokens_in), 0) AS tokens_in, coalesce(sum(tokens_out), 0) AS tokens_out, "
           "round(coalesce(sum(cost_rub), 0)::numeric, 4)::float AS cost_rub, count(*) FILTER (WHERE NOT ok) AS errors")
    spent = float(_one(conn, "SELECT coalesce(sum(cost_rub), 0) AS s FROM llm_calls WHERE ts >= %s",
                       (day_start(tz),))["s"])
    by_day = _rows(conn, f"SELECT (ts AT TIME ZONE %s)::date AS day, {agg} FROM llm_calls WHERE ts >= %s "
                         "GROUP BY 1 ORDER BY 1", (tz, since))
    return {
        "daily_budget_rub": cfg.daily_budget_rub,
        "spent_today_rub": round(spent, 4),
        "remaining_today_rub": round(cfg.daily_budget_rub - spent, 4),
        "budget_timezone": tz,
        "by_day": [r | {"day": r["day"].isoformat()} for r in by_day],
        "by_stage": _rows(conn, f"SELECT stage, {agg} FROM llm_calls WHERE ts >= %s GROUP BY 1 ORDER BY cost_rub DESC",
                          (since,)),
        "by_model": _rows(conn, f"SELECT model, model_role, {agg} FROM llm_calls WHERE ts >= %s GROUP BY 1, 2 "
                                "ORDER BY cost_rub DESC", (since,)),
        "recent_errors": _rows(conn, "SELECT ts, stage, article_id, model, error FROM llm_calls WHERE NOT ok "
                                     "ORDER BY ts DESC LIMIT 50"),
    }


@app.get("/api/taxonomy")
def taxonomy(settings: Settings = Depends(settings_dep)):
    return yaml.safe_load(settings.path(settings.cfg.header.taxonomy_file).read_text("utf-8"))


from .v1 import router as v1_router  # noqa: E402  (роутер ссылается на db/settings этого пакета)

app.include_router(v1_router)


@app.on_event("startup")
def _warm_embedder() -> None:
    """Загрузить модель эмбеддингов в фоне, чтобы первый /api/v1/news/search не ждал её ~5 с."""
    import threading

    from .v1 import _embedder

    if get_settings().cfg.embeddings.provider == "local":
        threading.Thread(target=lambda: _embedder().embed_one("прогрев", kind="query", stage="search"),
                         daemon=True).start()
