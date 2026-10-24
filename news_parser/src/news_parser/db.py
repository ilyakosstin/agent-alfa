"""Подключение к PostgreSQL, миграции и небольшие репозиторные функции."""
from __future__ import annotations

import gzip
import json
from datetime import datetime
from typing import Any, Iterable

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .logging_setup import get_logger
from .settings import Settings

log = get_logger(__name__)


def connect(settings: Settings) -> psycopg.Connection:
    return psycopg.connect(settings.env.database_url, autocommit=True, row_factory=dict_row, options="-c TimeZone=UTC")


def to_vector(v: Iterable[float] | None) -> str | None:
    """Список float → литерал pgvector (`'[0.1,0.2]'`), передаётся с `::vector`."""
    if v is None:
        return None
    return "[" + ",".join(f"{x:.6g}" for x in v) + "]"


def migrate(conn: psycopg.Connection, settings: Settings) -> list[str]:
    # worker и api мигрируют при старте одновременно — сериализуем advisory-локом
    conn.execute("SELECT pg_advisory_lock(7342001)")
    try:
        return _migrate(conn, settings)
    finally:
        conn.execute("SELECT pg_advisory_unlock(7342001)")


def _migrate(conn: psycopg.Connection, settings: Settings) -> list[str]:
    conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())")
    done = {r["name"] for r in conn.execute("SELECT name FROM schema_migrations")}
    applied = []
    for path in sorted(settings.path("db/migrations").glob("*.sql")):
        if path.name in done:
            continue
        sql = path.read_text("utf-8").replace("{{EMBEDDING_DIM}}", str(settings.cfg.embeddings.dim))
        with conn.transaction():
            conn.execute(sql)
            conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,))
        log.info("migration applied", name=path.name)
        applied.append(path.name)
    return applied


# --- sources ---------------------------------------------------------------

SOURCE_FIELDS = ("name", "description", "homepage", "rss", "type", "credibility_class", "trust", "lang",
                 "poll_interval_min", "enabled")


def upsert_source(conn: psycopg.Connection, src: dict[str, Any]) -> None:
    cols = ("id", *SOURCE_FIELDS)
    values = [src.get(c) for c in cols]
    updates = ", ".join(f"{c} = EXCLUDED.{c}" for c in SOURCE_FIELDS)
    conn.execute(
        f"INSERT INTO sources ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) "
        f"ON CONFLICT (id) DO UPDATE SET {updates}",
        values,
    )


def update_source(conn: psycopg.Connection, source_id: str, **fields: Any) -> None:
    if not fields:
        return
    sets = ", ".join(f"{k} = %s" for k in fields)
    vals = [Jsonb(v) if isinstance(v, (dict, list)) else v for v in fields.values()]
    conn.execute(f"UPDATE sources SET {sets} WHERE id = %s", [*vals, source_id])


# --- articles --------------------------------------------------------------

JSON_COLS = {"meta_json", "paragraphs", "header_json"}


def update_article(conn: psycopg.Connection, article_id: int, **fields: Any) -> None:
    sets, vals = [], []
    for k, v in fields.items():
        if k == "embedding":
            sets.append("embedding = %s::vector")
            vals.append(to_vector(v))
        else:
            sets.append(f"{k} = %s")
            vals.append(Jsonb(v) if k in JSON_COLS and v is not None else v)
    sets.append("updated_at = now()")
    conn.execute(f"UPDATE articles SET {', '.join(sets)} WHERE id = %s", [*vals, article_id])


def insert_discovered(conn: psycopg.Connection, source_id: str, url: str, url_canonical: str, method: str,
                      title: str | None, published_at: datetime | None, rubric: str | None) -> bool:
    cur = conn.execute(
        "INSERT INTO articles (source_id, url, url_canonical, discovery_method, feed_title, published_at, "
        "published_at_source, rubric, status) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'discovered') "
        "ON CONFLICT (url_canonical) DO NOTHING",
        (source_id, url, url_canonical, method, title, published_at, "feed" if published_at else None, rubric),
    )
    return cur.rowcount > 0


def queue(conn: psycopg.Connection, statuses: list[str], limit: int, max_attempts: int,
          min_relevance: float | None = None) -> list[dict[str, Any]]:
    """Статьи во входных статусах стадии; failed_* — только пока attempts < max_attempts. Свежие первыми."""
    return conn.execute(
        "SELECT a.*, s.type AS source_type, s.name AS source_name FROM articles a JOIN sources s ON s.id = a.source_id "
        "WHERE a.status = ANY(%s) AND (a.status NOT LIKE 'failed_%%' OR a.attempts < %s) "
        "AND (%s::real IS NULL OR coalesce(a.business_relevance, 0) >= %s::real OR a.priority > 0) "
        "ORDER BY a.priority DESC, a.published_at DESC NULLS LAST, a.id DESC LIMIT %s",
        (statuses, max_attempts, min_relevance, min_relevance, limit),
    ).fetchall()


def save_raw_page(conn: psycopg.Connection, url: str, status_code: int | None, headers: dict[str, str] | None,
                  body: bytes, content_type: str = "text/html") -> int:
    row = conn.execute(
        "INSERT INTO raw_pages (url, status_code, headers, content_type, html_gz) VALUES (%s, %s, %s, %s, %s) RETURNING id",
        (url, status_code, Jsonb(headers or {}), content_type, gzip.compress(body)),
    ).fetchone()
    return row["id"]


def load_raw_page(conn: psycopg.Connection, raw_id: int) -> tuple[bytes, str] | None:
    row = conn.execute("SELECT html_gz, content_type FROM raw_pages WHERE id = %s", (raw_id,)).fetchone()
    if not row or row["html_gz"] is None:
        return None
    return gzip.decompress(row["html_gz"]), row["content_type"] or "text/html"


def json_dumps(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False, default=str)
