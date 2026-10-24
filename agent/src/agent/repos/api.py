"""Лента новостей из сервиса ../news_parser (публичный API v1): реализация протокола NewsRepo.

Адрес и порт — `news.api` в config.yaml. Соединение открывается лениво, окно новостей кэшируется на `cache_sec`.
Ответы /api/v1/news приводятся к тому же `Article`, что и мок-файлы, поэтому инструменты агента не меняются.
"""
from __future__ import annotations

import re
import threading
import time
from datetime import datetime, timedelta

import httpx

from ..schemas import Article, ArticleFact, ArticleHeader, Chunk

INCLUDE = "header,chunks,facts"


class NewsApiError(RuntimeError):
    pass


def to_article(it: dict) -> Article:
    h = it.get("header") or {}
    tags = it.get("tags") or {}
    src = it.get("source") or {}
    chunks = [Chunk(idx=c["idx"], text=c["text"]) for c in it.get("chunks") or []]
    text = it.get("text") or ""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()] if text else [c.text for c in chunks]
    if not chunks:                                   # статья без чанков: берём текст целиком или описание
        base = text or it.get("description") or it.get("summary") or it.get("title") or ""
        chunks = [Chunk(idx=0, text=base)]
        paragraphs = paragraphs or [base]
    pick = lambda k: h.get(k) if h.get(k) is not None else tags.get(k, [])  # noqa: E731
    header = ArticleHeader(
        summary=h.get("summary") or it.get("summary") or it.get("title") or "",
        event_type=h.get("event_type") or it.get("event_type") or "other",
        okved_sections=pick("okved_sections"), okved_codes=pick("okved_codes"), products_affected=pick("products_affected"),
        macro_factors=pick("macro_factors"), regions=pick("regions") or ["RU"], trade_countries=pick("trade_countries"),
        company_size_relevance=pick("company_size_relevance"), ownership_relevance=pick("ownership_relevance"),
        direction=h.get("direction") or it.get("direction") or "neutral", horizon=h.get("horizon") or it.get("horizon") or "months",
        business_relevance=min(1.0, max(0.0, float(it.get("business_relevance") or h.get("business_relevance") or 0))))
    last = len(chunks) - 1
    facts = [ArticleFact(text=f["text"], quote=f["quote"], chunk_idx=min(f.get("chunk_idx") or 0, last),
                         kind=f.get("kind") or "fact") for f in it.get("facts") or [] if f.get("quote")]
    stype = src.get("type") or "media"
    return Article(id=str(it["id"]), kind="article", event_id=None if it.get("event_id") is None else str(it["event_id"]), title=it["title"], url=it.get("url") or "",
                   source=src.get("name") or src.get("id") or "", source_type=stype,
                   trust=min(1.0, max(0.0, float(src.get("trust") or 0.5))),
                   published_at=datetime.fromisoformat(str(it["published_at"]).replace("Z", "+00:00")),
                   header=header, paragraphs=paragraphs, chunks=chunks, facts=facts)


class ApiNewsRepo:
    def __init__(self, host: str = "localhost", port: int = 8000, scheme: str = "http", now: datetime | None = None,
                 window_days: int = 14, max_articles: int = 200, timeout_sec: float = 30, cache_sec: float = 60,
                 client: httpx.Client | None = None):
        self.base = f"{scheme}://{host}:{port}/api/v1"
        self._client = client or httpx.Client(timeout=timeout_sec)
        self._now = now or datetime.now().astimezone()
        self._window, self._max, self._cache_sec = window_days, max_articles, cache_sec
        self._list: list[Article] | None = None
        self._list_at = 0.0
        self._by_id: dict[str, Article] = {}
        self._lock = threading.Lock()

    def _get(self, path: str, **params) -> dict:
        try:
            r = self._client.get(self.base + path, params={k: v for k, v in params.items() if v is not None})
            r.raise_for_status()
            return r.json()
        except (httpx.HTTPError, ValueError) as e:
            raise NewsApiError(f"news_parser недоступен или вернул ошибку ({self.base}{path}): {e}") from e

    def _items(self, raw: list[dict]) -> list[Article]:
        out = []
        for it in raw:
            try:
                a = to_article(it)
            except Exception:  # noqa: BLE001 — битую запись пропускаем, остальные нужны
                continue
            self._by_id[a.id] = a
            out.append(a)
        return out

    def all(self) -> list[Article]:
        """Окно последних `window_days` дней, новые первыми (body_done + header_done)."""
        with self._lock:
            if self._list is not None and time.time() - self._list_at < self._cache_sec:
                return self._list
            since = (self._now - timedelta(days=self._window)).astimezone().isoformat()
            items: list[dict] = []
            while len(items) < self._max:
                page = self._get("/news", limit=min(100, self._max - len(items)), offset=len(items), since=since,
                                 status="body_done,header_done", include=INCLUDE)
                items += page["items"]
                if len(page["items"]) < 1 or len(items) >= page["total"]:
                    break
            self._list, self._list_at = self._items(items), time.time()
            return self._list

    def get(self, article_id: str) -> Article | None:
        if article_id in self._by_id and self._by_id[article_id].paragraphs:
            return self._by_id[article_id]
        if not article_id.isdigit():
            return None
        try:
            it = self._get(f"/news/{article_id}", include="header,chunks,facts,text")
        except NewsApiError as e:
            if "404" in str(e):
                return None
            raise
        got = self._items([it])
        return got[0] if got else None

    def by_event(self, event_id: str) -> list[Article]:
        return [a for a in self.all() if a.event_id == event_id]

    def search(self, query: str, limit: int) -> list[tuple[Article, float]]:
        since = (self._now - timedelta(days=self._window)).astimezone().isoformat()
        res = self._get("/news/search", q=query, since=since, limit=min(limit, 50), include=INCLUDE)
        arts = self._items(res["items"])
        by_id = {str(i["id"]): i.get("score", 0.0) for i in res["items"]}
        return [(a, float(by_id.get(a.id, 0.0))) for a in arts]

    def health(self) -> dict:
        return self._get("/health")


def news_api_up(host: str, port: int, scheme: str = "http", timeout: float = 1.5) -> bool:
    try:
        r = httpx.get(f"{scheme}://{host}:{port}/api/v1/health", timeout=timeout)
        return r.status_code == 200 and r.json().get("ok") is True     # не любой ответ 200 (например, чужой сервис на порту)
    except (httpx.HTTPError, ValueError):
        return False
