"""Хранилище (SPEC §16.2): интерфейс StoryStore + файловая реализация. Сюжеты можно хранить в БД (news_parser: таблица events),
профили и результаты — файлами в var/."""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Protocol

from .models import Article, BusinessProfile, RelevanceResult, Story


class StoryStore(Protocol):
    def get_story(self, story_id: str) -> Story | None: ...
    def save_story(self, story: Story) -> None: ...
    def list_stories(self) -> list[Story]: ...
    def story_of_article(self, article_id: str) -> str | None: ...
    def link_article(self, article_id: str, story_id: str) -> None: ...
    def next_story_id(self) -> str: ...
    def save_article(self, article: Article) -> None: ...
    def get_article(self, article_id: str) -> Article | None: ...


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(text, "utf-8")
    os.replace(tmp, path)


class JsonStoryStore:
    def __init__(self, root: Path):
        self.dir = root / "stories"
        self.articles_dir = root / "articles"
        self.index_file = root / "article_index.json"
        self._lock = threading.RLock()
        self.dir.mkdir(parents=True, exist_ok=True)

    def _index(self) -> dict:
        return json.loads(self.index_file.read_text("utf-8")) if self.index_file.exists() else {"next": 1, "articles": {}}

    def get_story(self, story_id: str) -> Story | None:
        p = self.dir / f"{Path(story_id).name}.json"
        return Story.model_validate_json(p.read_text("utf-8")) if p.exists() else None

    def save_story(self, story: Story) -> None:
        with self._lock:
            _atomic_write(self.dir / f"{story.story_id}.json", story.model_dump_json(indent=1))

    def list_stories(self) -> list[Story]:
        return [Story.model_validate_json(p.read_text("utf-8")) for p in sorted(self.dir.glob("st_*.json"))]

    def list_recent(self, since) -> list[Story]:
        return [s for s in self.list_stories() if (s.last_updated if s.last_updated.tzinfo else s.last_updated.replace(tzinfo=since.tzinfo)) >= since]

    def story_of_article(self, article_id: str) -> str | None:
        return self._index()["articles"].get(str(article_id))

    def link_article(self, article_id: str, story_id: str) -> None:
        with self._lock:
            idx = self._index()
            idx["articles"][str(article_id)] = story_id
            _atomic_write(self.index_file, json.dumps(idx, ensure_ascii=False))

    def next_story_id(self) -> str:
        with self._lock:
            idx = self._index()
            n = idx["next"]
            idx["next"] = n + 1
            _atomic_write(self.index_file, json.dumps(idx, ensure_ascii=False))
            return f"st_{n:04d}"

    def save_article(self, article: Article) -> None:
        _atomic_write(self.articles_dir / f"{Path(str(article.id)).name}.json", article.model_dump_json())

    def get_article(self, article_id: str) -> Article | None:
        p = self.articles_dir / f"{Path(str(article_id)).name}.json"
        return Article.model_validate_json(p.read_text("utf-8")) if p.exists() else None

    def clear(self) -> None:
        with self._lock:
            for p in list(self.dir.glob("st_*.json")) + list(self.articles_dir.glob("*.json")):
                p.unlink()
            if self.index_file.exists():
                self.index_file.unlink()


class Store:
    """Профили компаний, результаты оценок и (по умолчанию) сюжеты — в файлах."""

    def __init__(self, root: Path, stories: StoryStore | None = None):
        self.root = root
        self.profiles_dir = root / "profiles"
        self.results_dir = root / "results"
        self.stories: StoryStore = stories or JsonStoryStore(root)
        self._lock = threading.RLock()
        for d in (self.profiles_dir, self.results_dir):
            d.mkdir(parents=True, exist_ok=True)

    # профили
    def save_profile(self, p: BusinessProfile) -> None:
        _atomic_write(self.profiles_dir / f"{p.company_id}.json", p.model_dump_json(indent=1))

    def get_profile(self, company_id: str) -> BusinessProfile | None:
        f = self.profiles_dir / f"{Path(company_id).name}.json"
        return BusinessProfile.model_validate_json(f.read_text("utf-8")) if f.exists() else None

    def list_profiles(self) -> list[BusinessProfile]:
        return [BusinessProfile.model_validate_json(p.read_text("utf-8")) for p in sorted(self.profiles_dir.glob("*.json"))]

    # результаты
    def save_result(self, r: RelevanceResult) -> None:
        _atomic_write(self.results_dir / r.company_id / f"{r.story_id}.json", r.model_dump_json(indent=1))

    def get_result(self, company_id: str, story_id: str) -> RelevanceResult | None:
        f = self.results_dir / Path(company_id).name / f"{Path(story_id).name}.json"
        return RelevanceResult.model_validate_json(f.read_text("utf-8")) if f.exists() else None

    def list_results(self, company_id: str) -> list[RelevanceResult]:
        d = self.results_dir / Path(company_id).name
        return [RelevanceResult.model_validate_json(p.read_text("utf-8")) for p in sorted(d.glob("st_*.json"))] if d.exists() else []

    def clear_results(self, company_id: str | None = None) -> None:
        import shutil
        for d in ([self.results_dir / company_id] if company_id else list(self.results_dir.glob("*"))):
            shutil.rmtree(d, ignore_errors=True)
