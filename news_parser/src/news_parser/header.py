"""Стадия 4 — header статьи (быстрая LLM, SPEC §8)."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .llm import LlmClient, Prompt, sanitize
from .logging_setup import get_logger
from .taxonomy import ENUM_FIELDS, OKVED_CODE, Taxonomy
from .textnorm import normalize, quote_in

log = get_logger(__name__)


def _listify(v: Any) -> list:
    if v is None or v == "":
        return []
    return v if isinstance(v, list) else [v]


class Entity(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: str
    type: str | None = None
    inn: str | None = None

    @field_validator("inn", mode="before")
    @classmethod
    def _inn(cls, v):
        return None if v in (None, "", "null") else str(v)


class HeaderFact(BaseModel):
    model_config = ConfigDict(extra="ignore")
    text: str
    quote: str


class ArticleHeader(BaseModel):
    """Ответ LLM; поля вне схемы отбрасываются (SPEC §9.4)."""
    model_config = ConfigDict(extra="ignore")

    title: str | None = None
    summary: str = ""
    event_type: str = "other"
    entities: list[Entity] = Field(default_factory=list)
    okved_sections: list[str] = Field(default_factory=list)
    okved_codes: list[str] = Field(default_factory=list)
    regions: list[str] = Field(default_factory=list)
    products_affected: list[str] = Field(default_factory=list)
    trade_countries: list[str] = Field(default_factory=list)
    macro_factors: list[str] = Field(default_factory=list)
    company_size_relevance: list[str] = Field(default_factory=list)
    ownership_relevance: list[str] = Field(default_factory=list)
    direction: str = "neutral"
    horizon: str = "months"
    facts: list[HeaderFact] = Field(default_factory=list)
    claims_vs_opinions: str = ""
    business_relevance: float = Field(0.0, ge=0, le=1)

    @field_validator("okved_sections", "okved_codes", "regions", "products_affected", "trade_countries",
                     "macro_factors", "company_size_relevance", "ownership_relevance", "entities", "facts",
                     mode="before")
    @classmethod
    def _lists(cls, v):
        return _listify(v)

    @field_validator("okved_sections", "okved_codes", "regions", "products_affected", "trade_countries",
                     "macro_factors", "company_size_relevance", "ownership_relevance")
    @classmethod
    def _strs(cls, v: list) -> list[str]:
        return [str(x).strip() for x in v if str(x).strip()]

    @field_validator("business_relevance", mode="before")
    @classmethod
    def _clamp(cls, v):
        try:
            return min(1.0, max(0.0, float(v)))
        except (TypeError, ValueError):
            return 0.0

    @field_validator("summary", "claims_vs_opinions", mode="before")
    @classmethod
    def _str(cls, v):
        return "" if v is None else str(v)


def clean_header(h: ArticleHeader, tax: Taxonomy, text: str, meta_title: str | None, max_facts: int,
                 article_id: int | None = None) -> tuple[ArticleHeader, int, int]:
    """Пост-обработка (SPEC §8.3): фильтр кодов, title из метаданных, проверка цитат.

    → (header, всего фактов, промахов цитат).
    """
    def unknown(field: str, value: str) -> None:
        log.warning("unknown taxonomy code", stage="header", article=article_id, field=field, value=value)

    for field in ENUM_FIELDS:
        allowed = tax.codes(field)
        value = getattr(h, field)
        if isinstance(value, list):
            kept = []
            for x in value:
                if x in allowed:
                    if x not in kept:
                        kept.append(x)
                else:
                    unknown(field, x)
            setattr(h, field, kept)
        elif value not in allowed:
            unknown(field, value)
            setattr(h, field, {"event_type": "other", "direction": "neutral", "horizon": "months"}[field])

    codes = []
    for c in h.okved_codes:
        if OKVED_CODE.match(c) and c not in codes:
            codes.append(c)
        elif not OKVED_CODE.match(c):
            unknown("okved_codes", c)
    h.okved_codes = codes

    countries, allowed_c = [], tax.codes("trade_countries")
    for c in h.trade_countries:
        c = c.upper()
        if (c in allowed_c or tax.allows_other("trade_countries")) and c not in countries:
            countries.append(c)
    h.trade_countries = countries

    entity_types = tax.codes("entity_types")
    for e in h.entities:
        if e.type not in entity_types:
            e.type = None

    if meta_title:
        h.title = meta_title

    text_norm = normalize(text)
    facts = h.facts[:max_facts]
    kept = [f for f in facts if quote_in(f.quote, text_norm)]
    misses = len(facts) - len(kept)
    if misses:
        log.warning("quote misses", stage="header", article=article_id, misses=misses)
    h.facts = kept
    return h, len(facts), misses


def extract_header(llm: LlmClient, prompt: Prompt, tax: Taxonomy, article: dict, text: str, max_input_chars: int,
                   max_facts: int, role: str) -> tuple[ArticleHeader, int, int]:
    h = llm.structured(
        "header", role, prompt, ArticleHeader, article_id=article.get("id"),
        taxonomy=tax.prompt_text(),
        title=sanitize(article.get("title") or ""),
        description=sanitize(article.get("description") or ""),
        source_name=article.get("source_name") or "",
        source_type=article.get("source_type") or "",
        published_at=str(article.get("published_at") or ""),
        max_facts=max_facts,
        article_text=sanitize(text[:max_input_chars]),
    )
    # У аналитики заголовок разобран эвристикой из Markdown — тут модель точнее метаданных
    meta_title = None if article.get("source_type") == "alfa_analytics" else article.get("title")
    return clean_header(h, tax, text, meta_title, max_facts, article.get("id"))
