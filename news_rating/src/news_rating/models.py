"""Модели данных (SPEC §4–§6, §12.5). Все сериализуются в JSON."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Base(BaseModel):
    model_config = ConfigDict(extra="ignore")


# --- вход: статья (подмножество ответа news_parser /api/v1/news) -------------------------------------------

class Source(Base):
    id: str = ""
    name: str = ""
    type: str = "media"
    trust: float = 0.5


class Entity(Base):
    name: str
    type: str = "other"


class ArticleFact(Base):
    text: str
    quote: str = ""
    kind: str = "fact"
    confidence: float | None = None


class ArticleNumber(Base):
    metric: str
    value: float
    unit: str | None = None
    date: str | None = None
    quote: str = ""


class Article(Base):
    id: str
    url: str = ""
    source: Source = Field(default_factory=Source)
    is_alfa_analytics: bool = False
    title: str
    description: str | None = None
    published_at: datetime
    summary: str | None = None
    event_type: str | None = None
    horizon: str | None = None
    entities: list[Entity] = []
    facts: list[ArticleFact] = []
    numbers: list[ArticleNumber] = []
    text: str | None = None

    def corpus(self) -> str:
        parts = [self.title, self.description or "", self.summary or "", self.text or ""]
        parts += [f.text + " " + f.quote for f in self.facts]
        return "\n".join(p for p in parts if p)


# --- сюжет ----------------------------------------------------------------------------------------------

class StoryArticle(Base):
    article_id: str
    source: str = ""
    source_name: str = ""
    trust: float = 0.5
    published_at: datetime
    title: str = ""
    role: Literal["main", "representative", "update", "repeat"] = "representative"
    same_event_level: int | None = None


class StoryFact(Base):
    text: str
    quote: str = ""
    article_id: str = ""
    kind: str = "fact"


class ImpactEntry(Base):
    level: int
    value: float
    quote: str = ""
    why: str = ""
    flags: list[str] = []


class StoryInsight(Base):
    id: str
    content: str
    kind: str = "opportunity"
    audience: list[list[dict]] = []


class Story(Base):
    story_id: str
    card_version: int = 0
    status: Literal["new", "developing", "closed"] = "new"
    first_seen: datetime
    last_updated: datetime
    title: str = ""
    lead: str = ""
    event_type: str = "other"
    categories: list[str] = []
    horizon: str = "tactical"
    certainty: dict = Field(default_factory=lambda: {"level": 2})
    event_time: datetime | None = None
    entities: list[Entity] = []
    facts: list[StoryFact] = []
    numbers: list[dict] = []
    articles: list[StoryArticle] = []
    n_outlets: int = 1
    max_trust: float = 0.5
    single_source: bool = True
    importance_prior: float = 0.0
    previous_story_id: str | None = None
    embedding: list[float] | None = None
    embedder: str | None = None
    dirty: bool = True                      # карточка требует пересборки
    analysis_hash: str | None = None
    analyzed_version: int | None = None
    impact: dict[str, ImpactEntry] = {}
    audience: list[list[dict]] = []
    audience_scope: str = "targeted"
    special_audience: list[str] = []
    special_embeddings: list[list[float]] = []
    insights: list[StoryInsight] = []
    flags: list[str] = []

    def corpus(self) -> str:
        return "\n".join([self.title, self.lead, *[f.text + " " + f.quote for f in self.facts]])


# --- компания -------------------------------------------------------------------------------------------

class CompanyTag(Base):
    tag: str
    role: str | None = None
    weight: float = 1.0
    confidence: float = 1.0
    source: str = "questionnaire"
    evidence: list[str] = []


class SpecialItem(Base):
    text: str
    embedding: list[float] | None = None
    evidence: list[str] = []
    source: str = "llm"


class DependencyEntry(Base):
    level: int
    value: float
    confidence: Literal["high", "medium", "low"] = "low"
    source: list[str] = []
    why: list[str] = []
    rule_level: int | None = None
    prior_level: int | None = None
    llm_level: int | None = None


class BusinessProfile(Base):
    company_id: str
    name: str = ""
    profile_version: int = 1
    created_at: datetime | None = None
    answers: dict[str, Any] = {}
    completeness: float = 0.0
    missing_blocks: list[str] = []
    description: str = ""
    tags: list[CompanyTag] = []
    special: list[SpecialItem] = []
    suggested_tags: list[dict] = []
    dependency: dict[str, DependencyEntry] = {}
    low_confidence_factors: list[str] = []
    description_embedding: list[float] | None = None
    embedder: str | None = None
    flags: list[str] = []


# --- результат оценки -----------------------------------------------------------------------------------

class RelevanceResult(Base):
    story_id: str
    company_id: str
    card_version: int
    profile_version: int
    S_pre: float
    S: float
    tier: Literal["critical", "shown", "below_floor", "below_pre"]
    needs_review: bool = False
    channels: dict[str, float] = {}
    weights: dict[str, float] = {}
    certainty_mult: float = 1.0
    drivers: list[dict] = []
    tags: dict = {}
    insights: list[dict] = []
    direction: str | None = None
    direction_note: str = ""
    llm: dict = Field(default_factory=lambda: {"called": False, "calls": 0, "tokens": 0, "cost_rub": 0.0})
    importance_prior: float = 0.0
    freshness: float = 1.0
    rank: float = 0.0
    computed_at: datetime | None = None
    trace: dict = {}
