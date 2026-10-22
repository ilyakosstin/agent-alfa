"""Контракт discovery: chain of responsibility (SPEC §4.0)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from ..http import Fetcher
from ..settings import Config

Method = Literal["rss", "sitemap", "homepage_heuristic", "none"]


@dataclass
class Source:
    id: str
    name: str
    homepage: str
    type: str
    rss: str | None = None
    extractor_config: dict[str, Any] = field(default_factory=dict)
    http_cache: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "Source":
        return cls(
            id=row["id"], name=row["name"], homepage=row["homepage"], type=row["type"], rss=row.get("rss"),
            extractor_config=dict(row.get("extractor_config") or {}), http_cache=dict(row.get("http_cache") or {}),
        )


@dataclass
class DiscoveredLink:
    url: str                       # канонизированный (SPEC §5)
    title: str | None = None
    published_at: datetime | None = None
    rubric: str | None = None


@dataclass
class DiscoveryResult:
    method: Method
    links: list[DiscoveredLink]
    not_modified: bool = False     # 304 на ленте — не ошибка, просто нет новых ссылок

    @classmethod
    def empty(cls) -> "DiscoveryResult":
        return cls("none", [])


@dataclass
class DiscoveryContext:
    fetcher: Fetcher
    cfg: Config
    errors: list[str] = field(default_factory=list)
    tried: list[str] = field(default_factory=list)

    def cache_for(self, source: Source, url: str) -> dict:
        return source.http_cache.setdefault(url, {})


class DiscoveryHandler(ABC):
    name: str = "none"

    def __init__(self) -> None:
        self.next: DiscoveryHandler | None = None

    def handle(self, source: Source, ctx: DiscoveryContext) -> DiscoveryResult:
        ctx.tried.append(self.name)
        try:
            result = self.try_discover(source, ctx)
        except Exception as e:  # обработчик не должен ронять цепочку
            ctx.errors.append(f"{self.name}: {type(e).__name__}: {e}")
            result = None
        if result is not None and (result.links or result.not_modified):
            return result
        return self.next.handle(source, ctx) if self.next else DiscoveryResult.empty()

    @abstractmethod
    def try_discover(self, source: Source, ctx: DiscoveryContext) -> DiscoveryResult | None: ...
