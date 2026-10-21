"""Рубрики: allow / stop (SPEC §7.1)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import yaml


@dataclass
class Rubrics:
    allow: set[str]
    stop: set[str]

    @classmethod
    def load(cls, path: Path) -> "Rubrics":
        data = yaml.safe_load(path.read_text("utf-8")) or {}

        def norm(items) -> set[str]:
            out = set()
            for it in items or []:
                out |= {x.strip().lower() for x in str(it).split(",") if x.strip()}
            return out

        return cls(norm(data.get("allow")), norm(data.get("stop")))

    def check(self, candidates: list[str | None]) -> tuple[str, str | None]:
        """→ ("stop" | "allow" | "unknown", сработавшая рубрика). Стоп-рубрики проверяются первыми."""
        cands = [c.strip().lower() for c in candidates if c and c.strip()]
        for c in cands:
            if c in self.stop:
                return "stop", c
        for c in cands:
            if c in self.allow:
                return "allow", c
        return "unknown", None


def rubric_candidates(article: dict) -> list[str | None]:
    """articleSection / article:section (в meta), категория RSS (rubric), первый сегмент пути URL."""
    meta = article.get("meta_json") or {}
    segs = [s for s in urlsplit(article.get("url") or "").path.split("/") if s]
    return [meta.get("section"), article.get("rubric"), segs[0] if segs else None]
