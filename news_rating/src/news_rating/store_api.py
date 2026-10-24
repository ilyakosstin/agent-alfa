"""Только чтение: сюжеты из news_parser (GET /api/v1/stories). Оценка компания × сюжет считается на стороне потребителя (агента)."""
from __future__ import annotations

import time
from datetime import datetime

import httpx

from .models import Article, Story


class ApiStoryStore:
    def __init__(self, host: str = "localhost", port: int = 8000, scheme: str = "http", timeout: float = 30.0, ttl: float = 10.0, window_days: int = 14):
        self.base = f"{scheme}://{host}:{port}/api/v1"
        self.timeout, self.ttl, self.window_days = timeout, ttl, window_days
        self._cache: tuple[float, list[Story]] | None = None

    def _get(self, path: str, **params):
        r = httpx.get(self.base + path, params=params, timeout=self.timeout)
        r.raise_for_status()
        return r.json()

    def up(self) -> bool:
        try:
            httpx.get(self.base + "/health", timeout=3).raise_for_status()
            return True
        except Exception:      # noqa: BLE001
            return False

    def list_stories(self) -> list[Story]:
        if self._cache and time.time() - self._cache[0] < self.ttl:
            return self._cache[1]
        out, offset = [], 0
        while True:
            page = self._get("/stories", limit=200, offset=offset, analyzed="true")
            out += [Story.model_validate(x) for x in page["items"]]
            offset += len(page["items"])
            if not page["items"] or offset >= page["total"]:
                break
        self._cache = (time.time(), out)
        return out

    def get_story(self, story_id: str) -> Story | None:
        for s in self.list_stories():
            if s.story_id == story_id:
                return s
        try:
            return Story.model_validate(self._get(f"/stories/{story_id}")["story"])
        except Exception:     # noqa: BLE001
            return None

    def story_detail(self, story_id: str) -> dict | None:
        try:
            return self._get(f"/stories/{story_id}")
        except Exception:     # noqa: BLE001
            return None

    # --- интерфейс StoryStore: запись не поддерживается (сюжеты строит news_parser) ---------------------------
    def save_story(self, story: Story) -> None:
        raise PermissionError("сюжеты строит news_parser; запись через API не поддерживается")

    def story_of_article(self, article_id: str) -> str | None:
        for s in self.list_stories():
            if any(a.article_id == str(article_id) for a in s.articles):
                return s.story_id
        return None

    def link_article(self, article_id: str, story_id: str) -> None:
        raise PermissionError("read-only")

    def next_story_id(self) -> str:
        raise PermissionError("read-only")

    def save_article(self, article: Article) -> None:
        raise PermissionError("read-only")

    def get_article(self, article_id: str) -> Article | None:
        return None
