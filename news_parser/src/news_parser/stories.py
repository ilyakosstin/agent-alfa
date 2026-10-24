"""Сюжеты (модуль ../news_rating): событие news_parser (events, склейка без LLM) + карточка и анализ влияния.

Для каждого нового или изменившего состав события:
  1) собирается карточка сюжета (заголовок, изложение, факты с цитатами, тип, достоверность) — LLM fast;
  2) определяются факторы риска, которые затрагивает сюжет (сила влияния, без знака), теги-адресат и инсайты — LLM strong.
Результат — модель Story целиком в events.story_json; оценка «сюжет × компания» считается потребителем (агент, news_rating).
Однопоточно; повторный запуск не тратит токены, пока состав события не изменился (analysis_hash).
"""
from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path
from typing import Any

from . import db
from .logging_setup import get_logger
from .settings import Settings

log = get_logger(__name__)

HORIZON = {"immediate": "operative", "months": "tactical", "long_term": "strategic"}
DEGRADED = {"card_fallback", "impact_fallback"}


def rating_available() -> bool:
    try:
        import news_rating  # noqa: F401
        return True
    except ImportError:
        return False


class ParserLlmBackend:
    """Бэкенд news_rating поверх LlmClient парсера: вызовы попадают в llm_calls (stage='stories') и в дневной бюджет."""

    def __init__(self, llm, settings: Settings):
        self.llm, self.s = llm, settings

    def model_id(self, role: str) -> str:
        return self.s.model_id("strong" if role == "judge" else role)

    def complete(self, role: str, system: str, user: str, tag: str):
        from news_rating.llm import Reply

        t0 = time.monotonic()
        content, tin, tout, cost = self.llm.chat_usage("stories", "strong" if role == "judge" else role, tag.split(":")[0],
                                                       [{"role": "system", "content": system}, {"role": "user", "content": user}])
        return Reply(content, tin, tout, cost, self.model_id(role), int((time.monotonic() - t0) * 1000))


def to_rating_article(row: dict, facts: list[dict], numbers: list[dict]) -> dict:
    h = row.get("header_json") or {}
    return {
        "id": str(row["id"]), "url": row["url"],
        "source": {"id": row["source_id"], "name": row["source_name"], "type": row["source_type"], "trust": row["source_trust"] or 0.5},
        "is_alfa_analytics": row["source_type"] == "alfa_analytics", "title": row["title"] or row.get("feed_title") or "",
        "description": row["description"], "published_at": row["published_at"] or row["fetched_at"] or row["created_at"],
        "summary": h.get("summary"), "event_type": row["event_type"] or h.get("event_type"),
        "horizon": HORIZON.get(h.get("horizon") or "", None),
        "entities": [{"name": e.get("name", ""), "type": e.get("type", "other")} if isinstance(e, dict) else {"name": str(e)}
                     for e in h.get("entities", []) if e],
        "facts": [{"text": f["text"], "quote": f["quote"], "kind": f["kind"], "confidence": f["confidence"]} for f in facts],
        "numbers": [{"metric": n["metric"], "value": n["value"], "unit": n["unit"], "date": str(n["date"]) if n["date"] else None,
                     "quote": n["quote"]} for n in numbers],
        "text": row["text"]}


ARTICLE_SQL = """
SELECT a.id, a.url, a.title, a.feed_title, a.description, a.published_at, a.fetched_at, a.created_at, a.event_type, a.header_json, a.text,
       s.id AS source_id, s.name AS source_name, s.type AS source_type, s.trust AS source_trust
FROM articles a JOIN sources s ON s.id = a.source_id
"""


def load_articles(conn, where: str, params: tuple) -> list[dict]:
    rows = conn.execute(f"{ARTICLE_SQL} WHERE {where} ORDER BY coalesce(a.published_at, a.fetched_at, a.created_at), a.id", params).fetchall()
    ids = [r["id"] for r in rows]
    facts: dict[int, list] = {}
    numbers: dict[int, list] = {}
    if ids:
        for f in conn.execute("SELECT article_id, text, quote, kind, confidence FROM facts WHERE article_id = ANY(%s) ORDER BY id", (ids,)):
            facts.setdefault(f["article_id"], []).append(f)
        for n in conn.execute("SELECT article_id, metric, value, unit, date, quote FROM numbers WHERE article_id = ANY(%s) ORDER BY id", (ids,)):
            numbers.setdefault(n["article_id"], []).append(n)
    return [to_rating_article(r, facts.get(r["id"], []), numbers.get(r["id"], [])) for r in rows]


class PgStoryStore:
    """StoryStore (news_rating) в таблице events. Каждое обращение — своё короткое соединение (потокобезопасно)."""

    def __init__(self, settings: Settings):
        self.s = settings
        self.dim = settings.cfg.embeddings.dim

    @staticmethod
    def _eid(story_id: str) -> int:
        return int(story_id.removeprefix("ev_"))

    def get_story(self, story_id: str):
        from news_rating.models import Story

        with db.connect(self.s) as c:
            r = c.execute("SELECT story_json FROM events WHERE story_id = %s", (story_id,)).fetchone()
        return Story.model_validate(r["story_json"]) if r and r["story_json"] else None

    def save_story(self, story) -> None:
        from psycopg.types.json import Jsonb

        degraded = bool(DEGRADED & set(story.flags))
        analyzed = None if degraded else story.analyzed_version
        vec = db.to_vector(story.embedding) if story.embedding and len(story.embedding) == self.dim else None
        with db.connect(self.s) as c:
            c.execute("UPDATE events SET story_id = %s, story_json = %s, card_version = %s, analyzed_version = %s, story_status = %s, "
                      "story_updated_at = %s" + (", embedding = %s::vector" if vec else "") + " WHERE id = %s",
                      [story.story_id, Jsonb(story.model_dump(mode="json")), story.card_version, analyzed, story.status, story.last_updated,
                       *([vec] if vec else []), self._eid(story.story_id)])

    def list_stories(self):
        from news_rating.models import Story

        with db.connect(self.s) as c:
            return [Story.model_validate(r["story_json"]) for r in c.execute("SELECT story_json FROM events WHERE story_json IS NOT NULL ORDER BY id")]

    def list_recent(self, since: datetime):
        from news_rating.models import Story

        with db.connect(self.s) as c:
            return [Story.model_validate(r["story_json"]) for r in
                    c.execute("SELECT story_json FROM events WHERE story_json IS NOT NULL AND story_updated_at >= %s ORDER BY id", (since,))]

    def story_of_article(self, article_id: str):
        with db.connect(self.s) as c:
            r = c.execute("SELECT e.story_id FROM articles a JOIN events e ON e.id = a.event_id WHERE a.id = %s", (int(article_id),)).fetchone()
        return r["story_id"] if r else None

    def link_article(self, article_id: str, story_id: str) -> None:
        """Статья → событие; сводные поля события (первоисточник, число источников) обновляет events.refresh_event."""
        from . import events

        with db.connect(self.s) as c:
            old = c.execute("SELECT event_id FROM articles WHERE id = %s", (int(article_id),)).fetchone()
            c.execute("UPDATE articles SET event_id = %s, updated_at = now() WHERE id = %s", (self._eid(story_id), int(article_id)))
            events.refresh_event(c, self._eid(story_id))
            if old and old["event_id"] and old["event_id"] != self._eid(story_id):       # статья перенесена из лексического события
                if c.execute("SELECT 1 FROM articles WHERE event_id = %s LIMIT 1", (old["event_id"],)).fetchone():
                    events.refresh_event(c, old["event_id"])
                else:
                    c.execute("DELETE FROM events WHERE id = %s", (old["event_id"],))

    def next_story_id(self) -> str:
        with db.connect(self.s) as c:
            return f"ev_{c.execute('INSERT INTO events (n_sources) VALUES (1) RETURNING id').fetchone()['id']}"

    def save_article(self, article) -> None:
        return None

    def get_article(self, article_id: str):
        from news_rating.models import Article

        with db.connect(self.s) as c:
            arts = load_articles(c, "a.id = %s", (int(article_id),))
        return Article.model_validate(arts[0]) if arts else None


def build_service(settings: Settings, llm):
    """(StoryBuilder, ImpactAnalyzer) поверх PgStoryStore и LLM парсера."""
    from news_rating.embeddings import make_embedder
    from news_rating.impact import ImpactAnalyzer
    from news_rating.llm import Llm
    from news_rating.resources import Resources
    from news_rating.stories import StoryBuilder

    cfg = settings.cfg.stories
    res = Resources.load(settings.path(cfg.resources))
    errs = res.validate()
    if errs:
        raise ValueError("news_rating: справочники невалидны: " + "; ".join(errs[:3]))
    store = PgStoryStore(settings)
    emb = make_embedder("hash", dim=settings.cfg.embeddings.dim)
    nrl = Llm(ParserLlmBackend(llm, settings), res, prompts_dir=Path(settings.path(cfg.resources)).parent / "prompts")
    return StoryBuilder(res, store, emb, nrl), ImpactAnalyzer(res, store, emb, nrl), store


def cluster_pending(conn, settings: Settings, llm, limit: int = 100) -> dict[str, Any]:
    """Склейка новых статей в сюжеты с LLM-судьёй (news_rating.StoryBuilder). События создаются/дополняются в таблице events.
    Лексическая склейка events.py остаётся запасной: она подберёт то, что не обработано здесь (например, при исчерпанном бюджете)."""
    if not rating_available():
        return {"articles": 0, "skipped": "news_rating not installed"}
    from news_rating.models import Article

    rows = conn.execute("SELECT a.id FROM articles a JOIN sources s ON s.id = a.source_id WHERE a.event_id IS NULL AND a.duplicate_of IS NULL "
                        "AND a.status IN ('header_done', 'body_done') AND s.type <> 'alfa_analytics' "
                        "ORDER BY coalesce(a.published_at, a.fetched_at, a.created_at), a.id LIMIT %s", (limit,)).fetchall()
    if not rows:
        return {"articles": 0, "joined": 0, "created": 0}
    arts = [Article.model_validate(a) for a in load_articles(conn, "a.id = ANY(%s)", ([r["id"] for r in rows],))]
    builder, _, store = build_service(settings, llm)
    log_ = builder.ingest(arts, build_cards=False)
    out = {"articles": len(log_), "joined": sum(1 for x in log_ if x["decision"] == "join"), "created": sum(1 for x in log_ if x["decision"] == "new")}
    log.info("stories clustered", stage="stories", **out)
    return out


PENDING_SQL = """
WITH cur AS (
  SELECT e.id, e.story_id, e.card_version, e.analyzed_version, e.story_json IS NULL AS no_story, coalesce((e.story_json ->> 'dirty')::boolean, false) AS dirty,
         coalesce(jsonb_array_length(e.story_json -> 'articles'), 0) AS n_story,
         (SELECT count(*) FROM articles a WHERE a.event_id = e.id AND a.duplicate_of IS NULL
            AND a.status = ANY(%s)) AS n_now
  FROM events e)
SELECT id FROM cur WHERE n_now > 0 AND (%s OR no_story OR n_now <> n_story OR card_version = 0 OR dirty OR analyzed_version IS DISTINCT FROM card_version)
ORDER BY id LIMIT %s
"""


def sync_stories(conn, settings: Settings, llm, limit: int = 20, force: bool = False) -> dict[str, Any]:
    """Карточка и анализ для событий без сюжета, с изменившимся составом или с незавершённым анализом."""
    if not rating_available():
        log.warning("news_rating is not installed, stories disabled", stage="stories")
        return {"synced": 0, "skipped": "news_rating not installed"}
    cfg = settings.cfg.stories
    statuses = ["body_done"] if cfg.min_articles_body else ["header_done", "body_done"]
    ids = [r["id"] for r in conn.execute(PENDING_SQL, (statuses, force, limit)).fetchall()]
    if not ids:
        return {"synced": 0, "degraded": 0}
    from news_rating.models import Article

    builder, analyzer, store = build_service(settings, llm)
    out = {"synced": 0, "degraded": 0, "failed": 0}
    for eid in ids:
        if llm.budget.exhausted():
            log.warning("llm budget exhausted", stage="stories")
            break
        sid = f"ev_{eid}"
        t0 = time.monotonic()
        try:
            arts = [Article.model_validate(a) for a in load_articles(
                conn, "a.event_id = %s AND a.duplicate_of IS NULL AND a.status = ANY(%s)", (eid, statuses))]
            story = builder.from_group(sid, arts, previous=store.get_story(sid))
            if force:
                story.dirty, story.analysis_hash = True, None
                store.save_story(story)
            if story.dirty:
                story = builder.build_card(sid)
            if cfg.analyze:
                story = analyzer.analyze(sid, force=force)
            if DEGRADED & set(story.flags):          # LLM был недоступен: карточка/анализ временные — повторим в следующий проход
                story.dirty, story.analysis_hash = True, None
                store.save_story(story)
                out["degraded"] += 1
            else:
                out["synced"] += 1
            log.info("story synced", stage="stories", event=eid, story=sid, articles=len(arts), card=story.card_version,
                     factors=len(story.impact), flags=story.flags, dur_ms=int((time.monotonic() - t0) * 1000))
        except Exception:
            out["failed"] += 1
            log.exception("story failed", stage="stories", event=eid)
    return out
