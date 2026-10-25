"""Теги и их сравнение при ранжировании новостей (SPEC_tags.md). Без LLM в рантайме: правила + эмбеддинги + NLI."""
from __future__ import annotations

from .dict import TagDict
from .models import (
    CompanyProfile,
    FixedTag,
    MatchBasis,
    NewsTags,
    RelevanceOutput,
    SpecialRecord,
    TagMatch,
)

__all__ = [
    "TagDict",
    "FixedTag",
    "SpecialRecord",
    "CompanyProfile",
    "NewsTags",
    "TagMatch",
    "MatchBasis",
    "RelevanceOutput",
]
