"""Теги новости (SPEC_tags.md §5): фиксированные теги без предков + SPECIAL."""
from __future__ import annotations

from dataclasses import dataclass

from .models import NewsTags
from .special_service import RejectedSpecial, SpecialService


@dataclass
class NewsTagsResult:
    tags: NewsTags
    rejected: list[RejectedSpecial]


def build_news_tags(specials_svc: SpecialService, *, news_id: str, fixed: list[str], special_texts: list[str]) -> NewsTagsResult:
    unknown = [c for c in fixed if c not in specials_svc.tagdict]
    if unknown:
        raise ValueError(f"неизвестные теги новости: {unknown}")
    special_ids: list[str] = []
    rejected: list[RejectedSpecial] = []
    for text in special_texts:
        rec, norm = specials_svc.get_or_create(text, origin="news")
        if rec is None:
            rejected.append(specials_svc.log[-1])
            continue
        special_ids.append(rec.id)
    return NewsTagsResult(tags=NewsTags(news_id=news_id, fixed=fixed, specials=special_ids), rejected=rejected)
