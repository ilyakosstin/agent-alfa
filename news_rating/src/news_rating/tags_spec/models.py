"""Модели данных модуля тегов (SPEC_tags.md §3-§7)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Base(BaseModel):
    model_config = ConfigDict(extra="ignore")


class FixedTag(Base):
    """Запись тега словаря (SPEC §3.1)."""

    code: str
    facet: str
    parent: str | None = None
    exclusive_group: str | None = None
    description: str
    okved_prefixes: list[str] = []
    embedding: list[float] | None = None


class SpecialRecord(Base):
    """Запись SPECIAL (SPEC §6.3)."""

    id: str
    norm_text: str
    embedding: list[float] | None = None
    implied: list[tuple[str, float]] = []           # [(code, P_ent)]
    origin: Literal["company", "news"] = "company"
    usage_count: int = 0
    model_versions: dict[str, str] = {}


class DescriptionSentence(Base):
    text: str
    embedding: list[float] | None = None


class CompanyProfile(Base):
    """Профиль тегов компании (SPEC §4)."""

    company_id: str
    profile_version: int = 1
    fixed: list[str] = []                            # фиксированные теги компании
    fixed_closed: list[str] = []                      # fixed + все предки
    specials: list[str] = []                          # id SPECIAL компании
    implied: list[tuple[str, float]] = []             # выводимые теги всех SPECIAL + предки, (code, max P_ent)
    description_sentences: list[DescriptionSentence] = []
    profile_sentence: str = ""


class NewsTags(Base):
    """Теги новости (SPEC §5)."""

    news_id: str
    fixed: list[str] = []                             # без предков
    specials: list[str] = []


class MatchBasis(Base):
    kind: Literal["fixed", "special_implied", "no_tag", "special_id", "premise", "contradiction", "no_premise", "no_implied_required"]
    detail: str = ""
    premise: str | None = None
    score: float | None = None


class TagMatch(Base):
    news_tag: str
    kind: Literal["fixed", "special"]
    m: float
    basis: MatchBasis


class RelevanceOutput(Base):
    """Итог сравнения новости с компанией (SPEC §7.3)."""

    R: float
    matches: list[TagMatch] = []
    rejected_specials: list[dict] = []
