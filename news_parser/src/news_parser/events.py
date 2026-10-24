"""Склейка статей в события (SPEC §19, таблица `events`). Без LLM: бюджет не тратится.

Статья после header сравнивается со статьями уже собранных событий в окне ±`window_hours`. Сходство — взвешенная
сумма: пересечение основ слов заголовка и summary (косинус), пересечение сущностей из header, совпадение `event_type`;
если у обеих статей есть эмбеддинги, текстовая часть берёт максимум из лексической и векторной близости.
Если лучшее событие набрало ≥ `join_threshold` — статья присоединяется, иначе создаёт новое событие.
Первоисточник события — статья регулятора/раскрытия, затем с большим `trust`, затем самая ранняя.
"""
from __future__ import annotations

import json
import math
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from .logging_setup import get_logger
from .textnorm import normalize

log = get_logger(__name__)

PRIMARY_TYPES = ("regulator", "company_disclosure")

# Частые слова новостных заголовков, которые не различают события
STOP = set("""
и в во на по с со к ко о об от до за из у для при про над под без через после перед между а но или же ли не ни что как
это этот эта эти тот та те его ее их он она они мы вы я год года году лет млрд млн тыс руб рублей процента процентов
также будет может могут стал стала стало были было был есть всех всего более менее около уже еще только данным
сообщил сообщила заявил заявила рассказал рассказала источник источники новости новость компания компании россии рф
""".split())


@dataclass
class Item:
    """Статья в терминах склейки."""
    id: int
    title: str
    summary: str
    event_type: str
    entities: list[str]
    published_at: datetime
    source_id: str
    source_type: str
    trust: float
    embedding: list[float] | None = None
    event_id: int | None = None
    _stems: Counter = field(default_factory=Counter, repr=False)

    def stems(self) -> Counter:
        if not self._stems:
            self._stems = stem_counts(f"{self.title} {self.title} {self.summary}")  # заголовок весит вдвое
        return self._stems


def stem_counts(text: str, stem_len: int = 6) -> Counter:
    """Грубый стемминг для русского: первые `stem_len` символов слова (флексии отрезаются, корни совпадают)."""
    out: Counter = Counter()
    for w in normalize(text).split():
        if len(w) < 3 or w in STOP:
            continue
        out[w if w.isdigit() else w[:stem_len]] += 1
    return out


def cosine(a: Counter | list[float], b: Counter | list[float]) -> float:
    if isinstance(a, Counter):
        dot = sum(v * b.get(k, 0) for k, v in a.items())
        na, nb = math.sqrt(sum(v * v for v in a.values())), math.sqrt(sum(v * v for v in b.values()))
    else:
        dot = sum(x * y for x, y in zip(a, b))
        na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def entity_key(name: str) -> str:
    return " ".join(w[:6] for w in normalize(name).split() if w not in STOP)


def jaccard(a: list[str], b: list[str]) -> float | None:
    sa, sb = {entity_key(x) for x in a if x} - {""}, {entity_key(x) for x in b if x} - {""}
    if not sa or not sb:
        return None                     # нечего сравнивать — признак не учитывается
    return len(sa & sb) / len(sa | sb)


def similarity(a: Item, b: Item, w: dict[str, float]) -> tuple[float, dict[str, float]]:
    """Сходство двух статей ∈ [0, 1] и разложение по признакам (для лога и отладки порогов)."""
    text = cosine(a.stems(), b.stems())
    if a.embedding and b.embedding:
        text = max(text, cosine(a.embedding, b.embedding))
    parts: dict[str, float] = {"text": text}
    ent = jaccard(a.entities, b.entities)
    if ent is not None:
        parts["entities"] = ent
    if a.event_type and a.event_type == b.event_type and a.event_type != "other":
        parts["event_type"] = 1.0
    elif a.event_type and b.event_type and a.event_type != b.event_type:
        parts["event_type"] = 0.0
    used = {k: w[k] for k in parts if k in w}
    total = sum(used.values())
    score = sum(parts[k] * used[k] for k in used) / total if total else 0.0
    return score, parts


def best_event(item: Item, candidates: list[Item], cfg) -> tuple[int | None, float, dict]:
    """Событие с максимальным сходством среди статей-кандидатов (у которых уже есть event_id)."""
    best: tuple[int | None, float, dict] = (None, 0.0, {})
    window = timedelta(hours=cfg.window_hours)
    for c in candidates:
        if c.event_id is None or c.id == item.id or abs(c.published_at - item.published_at) > window:
            continue
        if cfg.min_text_similarity and cosine(item.stems(), c.stems()) < cfg.min_text_similarity \
                and not (item.embedding and c.embedding):
            continue                    # без общих слов разные события, даже если совпали тип и сущности
        s, parts = similarity(item, c, cfg.weights)
        if s > best[1]:
            best = (c.event_id, s, parts)
    if best[1] >= cfg.join_threshold:
        return best
    return None, best[1], best[2]


def primary_key(it: Item) -> tuple:
    """Чем меньше ключ, тем лучше первоисточник."""
    return (0 if it.source_type in PRIMARY_TYPES else 1, -it.trust, it.published_at, it.id)


# --- БД -------------------------------------------------------------------------------------------------------------

ITEM_SQL = """
SELECT a.id, coalesce(a.title, a.feed_title, '') AS title, a.header_json, a.event_type, a.event_id,
       coalesce(a.published_at, a.fetched_at, a.created_at) AS ts, a.embedding::text AS emb,
       s.id AS source_id, s.type AS source_type, s.trust
FROM articles a JOIN sources s ON s.id = a.source_id
"""


def _vector(text: str | None) -> list[float] | None:
    if not text:
        return None
    try:
        return [float(x) for x in json.loads(text)]
    except (ValueError, TypeError):
        return None


def to_item(r: dict) -> Item:
    h = r.get("header_json") or {}
    ts = r["ts"]
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return Item(id=r["id"], title=h.get("title") or r["title"] or "", summary=h.get("summary") or "",
                event_type=r.get("event_type") or h.get("event_type") or "",
                entities=[e.get("name", "") if isinstance(e, dict) else str(e) for e in h.get("entities", [])],
                published_at=ts, source_id=r["source_id"], source_type=r["source_type"], trust=r["trust"] or 0.0,
                embedding=_vector(r.get("emb")), event_id=r.get("event_id"))


def refresh_event(conn, event_id: int) -> None:
    """Пересчитать первоисточник, число источников и дату события по его статьям."""
    rows = conn.execute(ITEM_SQL + " WHERE a.event_id = %s", (event_id,)).fetchall()
    if not rows:
        return
    items = [to_item(r) for r in rows]
    p = min(items, key=primary_key)
    h = next(r["header_json"] for r in rows if r["id"] == p.id) or {}
    conn.execute(
        "UPDATE events SET primary_article_id = %s, first_seen_at = %s, n_sources = %s, summary = %s, header_json = %s "
        "WHERE id = %s",
        (p.id, min(i.published_at for i in items), len({i.source_id for i in items}), h.get("summary") or p.title,
         json.dumps(h, ensure_ascii=False), event_id))


def cluster_pending(conn, cfg, limit: int = 200) -> dict[str, int]:
    """Распределить по событиям статьи после header без event_id. Аналитика банка в события не входит."""
    pending = [to_item(r) for r in conn.execute(
        ITEM_SQL + " WHERE a.event_id IS NULL AND a.status IN ('header_done', 'body_done') "
                   "AND s.type <> 'alfa_analytics' ORDER BY ts, a.id LIMIT %s", (limit,)).fetchall()]
    stats = {"joined": 0, "created": 0}
    if not pending:
        return stats
    lo = min(i.published_at for i in pending) - timedelta(hours=cfg.window_hours)
    hi = max(i.published_at for i in pending) + timedelta(hours=cfg.window_hours)
    pool = [to_item(r) for r in conn.execute(
        ITEM_SQL + " WHERE a.event_id IS NOT NULL AND coalesce(a.published_at, a.fetched_at, a.created_at) "
                   "BETWEEN %s AND %s", (lo, hi)).fetchall()]
    for it in pending:
        with conn.transaction():
            event_id, score, parts = best_event(it, pool, cfg)
            if event_id is None:
                event_id = conn.execute("INSERT INTO events (primary_article_id, first_seen_at, n_sources) "
                                        "VALUES (%s, %s, 1) RETURNING id", (it.id, it.published_at)).fetchone()["id"]
                stats["created"] += 1
            else:
                stats["joined"] += 1
            conn.execute("UPDATE articles SET event_id = %s, updated_at = now() WHERE id = %s", (event_id, it.id))
            refresh_event(conn, event_id)
        it.event_id = event_id
        pool.append(it)
        log.debug("clustered", stage="events", article=it.id, event=event_id, score=round(score, 3),
                  parts={k: round(v, 3) for k, v in parts.items()})
    log.info("events done", stage="events", **stats)
    return stats


def rebuild(conn, cfg) -> dict[str, int]:
    """Пересобрать все события с нуля (после смены порогов)."""
    with conn.transaction():
        conn.execute("UPDATE articles SET event_id = NULL WHERE event_id IS NOT NULL")
        conn.execute("DELETE FROM events")
    total = {"joined": 0, "created": 0}
    while True:
        step = cluster_pending(conn, cfg, limit=500)
        for k in total:
            total[k] += step[k]
        if not any(step.values()):
            return total


def event_info(conn, event_id: int) -> dict[str, Any] | None:
    row = conn.execute("SELECT id, primary_article_id, first_seen_at, n_sources, summary FROM events WHERE id = %s",
                       (event_id,)).fetchone()
    if not row:
        return None
    arts = conn.execute("SELECT a.id, a.title, a.url, a.published_at, s.name AS source_name, s.type AS source_type "
                        "FROM articles a JOIN sources s ON s.id = a.source_id WHERE a.event_id = %s "
                        "ORDER BY a.published_at", (event_id,)).fetchall()
    return dict(row) | {"articles": [dict(a) | {"ref": f"article:{a['id']}"} for a in arts]}
