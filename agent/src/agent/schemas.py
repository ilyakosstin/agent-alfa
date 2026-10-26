"""Все Pydantic-модели: данные (мок-файлы), ответ агента, судья."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

# --------------------------------------------------------------------------- ответ агента (SPEC §5)

Origin = Literal["news_fact", "alfa_view", "company_data", "model_inference"]
UserRole = Literal["owner", "ceo", "cfo", "accountant", "treasurer", "clevel", "other"]


class BankFact(BaseModel):
    """Факт из позиции Альфа-Банка, использованный при выводе (только для model_inference): ссылка на цитату в базе знаний."""

    text: str = Field(description="Кратко (до ~12 слов): какой факт из позиции банка использован")
    ref: str = Field(description='"alfa:<doc>#pNN" — абзац базы знаний, полученный через search_alfa_kb/get_alfa_doc')
    quote: str = Field(description="Дословная цитата — целое предложение из этого абзаца")


class Step(BaseModel):
    """Шаг рассуждения внутри последствия: короткий пересказ (не цитата) + откуда взят. Цитата нужна только для проверки кодом."""
    text: str = Field(description="Короткий пересказ своими словами, одна мысль; не копируй цитату")
    origin: Origin
    refs: list[str] = Field(default_factory=list, description='те же форматы ссылок, что у Claim')
    quote: str | None = Field(None, description="Дословная цитата — целое предложение; обязательна для news_fact и alfa_view; пользователю не показывается")
    reasoning: str | None = Field(None, description="Для model_inference: как этот шаг следует из refs")


class Claim(BaseModel):
    text: str
    origin: Origin
    refs: list[str] = Field(
        default_factory=list,
        description='"article:12#chunk:3" | "web:<slug>#chunk:1" | "alfa:<doc>#p07" | "company:U_76:f03"',
    )
    quote: str | None = Field(None, description="Дословная цитата — целое предложение, в котором есть утверждение; "
                                                "обязательна для news_fact и alfa_view")
    reasoning: str | None = Field(None, description="Для model_inference: 1–2 предложения, как вывод получен из refs")
    bank_facts: list[BankFact] = Field(default_factory=list,
                                       description="Для model_inference: факты из позиции банка, на которых основан вывод (пусто, если позиция не использована)")
    applies: str = Field("", description="Только у последствий: одно короткое предложение — почему это риск или возможность именно для этой компании "
                                         "(опирайся на её профиль: продукты, отрасль, ВЭД, контрагентов); без ссылок и идентификаторов")
    details: list[Step] = Field(default_factory=list,
                                description="Только у последствий (consequences): от 2 до 5 шагов подробного вывода — из чего следует это последствие; "
                                            "по нажатию на последствие пользователь видит эти шаги")


class Card(BaseModel):
    """Карточка новости на главном экране: считается заранее дешёвой моделью (agent/cardmeta.py)."""
    icon: str
    headline: str = Field(description="Тезис, до 8 слов")
    hint: str = Field(description="Что сделать / на что обратить внимание, до 8 слов")


class Insight(BaseModel):
    sources: list[str] = Field(description='"article:12", "web:<slug>"; первым — первоисточник')
    title: str
    what_happened: list[Claim] = Field(description="Что произошло?")
    consequences: list[Claim] = Field(description="Какие последствия возможны? (риски и возможности); выводы опираются в том числе на позицию банка (bank_facts)")
    bank_view: list[Claim] = Field(default_factory=list, description="Устарело: позиция банка теперь внутри consequences (bank_facts); "
                                                                     "код заполняет поле сам для экрана клиента")
    no_bank_view: bool = Field(False, description="Считает код: True, если ни одно последствие не опирается на позицию банка")
    actions: list[str] = Field(description="Какие действия могут быть релевантны?")
    why_it_matters: list[Claim] = Field(description="Почему это важно именно этой компании? (нужен company_data)")
    basis: list[str] = Field(description="На чём основан вывод? refs всех использованных объектов")
    llm_relevance: float = Field(ge=0, le=1)
    llm_impact: float = Field(ge=0, le=1)
    llm_confidence: float = Field(ge=0, le=1)
    importance: float = Field(0, description="Считает код, не модель")
    importance_breakdown: dict[str, float] = Field(default_factory=dict)
    card: Card | None = Field(None, description="Считает код дешёвой моделью, не агент")


class SkippedItem(BaseModel):
    source: str
    reason: str


class Digest(BaseModel):
    company_id: str
    user_role: str | None = None
    question: str | None = None
    generated_at: datetime | None = None
    items: list[Insight]
    overall: list[Claim] = Field(default_factory=list, description="Только в глубоком дайджесте: совокупное влияние сюжетов на бизнес и возможности, "
                                                                    "которые они дают вместе (1–6 атомарных утверждений)")
    considered_but_skipped: list[SkippedItem] = Field(default_factory=list)
    data_gaps: list[str] = Field(default_factory=list)
    disclaimer: str = "Аналитика не является инвестиционной рекомендацией."


class ChatAnswer(BaseModel):
    text: str
    claims: list[Claim] = Field(default_factory=list)


# --------------------------------------------------------------------------- новости (формат news_parser)


class ArticleHeader(BaseModel):
    summary: str
    event_type: str = "other"
    okved_sections: list[str] = []
    okved_codes: list[str] = []
    products_affected: list[str] = []
    macro_factors: list[str] = []
    regions: list[str] = ["RU"]
    trade_countries: list[str] = []
    company_size_relevance: list[str] = []
    ownership_relevance: list[str] = []
    direction: str = "neutral"
    horizon: str = "months"
    business_relevance: float = Field(ge=0, le=1)


class Chunk(BaseModel):
    idx: int
    text: str


class ArticleFact(BaseModel):
    text: str
    quote: str
    chunk_idx: int
    kind: Literal["fact", "opinion", "forecast"] = "fact"


class Article(BaseModel):
    """Файл news/feed/<id>.json или web/pages/<slug>.json."""

    id: str
    kind: Literal["article", "web"] = "article"
    event_id: str | None = None
    title: str
    url: str
    source: str
    source_type: Literal["media", "news_agency", "regulator", "company_disclosure", "blog", "alfa_analytics", "external"] = "media"
    trust: float = Field(ge=0, le=1)
    published_at: datetime
    header: ArticleHeader | None = None
    paragraphs: list[str] = []
    chunks: list[Chunk] = []
    facts: list[ArticleFact] = []
    poison_pill: Literal["paywall", "captcha", "not_found"] | None = None

    @property
    def ref(self) -> str:
        return f"{self.kind}:{self.id}"

    @property
    def text(self) -> str:
        return "\n\n".join(self.paragraphs)

    @model_validator(mode="after")
    def _check(self) -> "Article":
        if self.poison_pill is None and (self.header is None or not self.chunks):
            raise ValueError("статья без poison_pill должна иметь header и chunks")
        for f in self.facts:
            if f.chunk_idx >= len(self.chunks):
                raise ValueError(f"fact: нет чанка {f.chunk_idx}")
        return self


class WebIndexItem(BaseModel):
    slug: str
    url: str
    title: str
    snippet: str
    published_at: datetime
    domain: str
    trust: float


# --------------------------------------------------------------------------- компания (SPEC §6.3)


class CompanyFact(BaseModel):
    id: str  # "U_76:f03"
    statement: str
    kind: Literal["observed", "derived", "estimate"]
    value: float | str | None = None
    unit: str | None = None
    basis: list[str] = []
    reasoning: str | None = None
    confidence: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def _estimate(self) -> "CompanyFact":
        if self.kind == "estimate" and self.value is None and not self.reasoning:
            raise ValueError("estimate требует value или reasoning")
        return self


class CompanyTags(BaseModel):
    okved_sections: list[str] = []
    okved_codes: list[str] = []
    products: list[str] = []
    trade_countries: list[str] = []
    regions: list[str] = []
    size: str = "large"
    ownership: str = "private"
    drivers: list[str] = Field(default_factory=list, description="macro_factors, от которых зависит компания")


class Counterparties(BaseModel):
    suppliers_by_okved: dict[str, float] = {}
    buyers_by_okved: dict[str, float] = {}
    share_counterparties_with_fts: float = 0
    top_counterparty_share: float = 0
    profile_coverage: float = 0
    n_suppliers: int = 0
    n_buyers: int = 0


class CompanyRaw(BaseModel):
    row: dict[str, Any]
    dictionary: dict[str, str] = {}
    derived: dict[str, Any] = {}


class CompanyBundle(BaseModel):
    company_id: str
    name: str
    raw: CompanyRaw
    facts: list[CompanyFact]
    narrative: str
    tags: CompanyTags
    counterparties: Counterparties


class UserEntry(BaseModel):
    """Роль, под которой входят в компанию: ключ (role), название (name), чем занимается и что важно, пресет скоринга."""
    user_id: str
    name: str
    role: str
    description: str = ""
    preset: str = "other"


# --------------------------------------------------------------------------- база знаний Альфы (SPEC §6.4)


class AlfaPara(BaseModel):
    id: str
    text: str


class AlfaTags(BaseModel):
    macro_factors: list[str] = []
    okved_sections: list[str] = []
    event_types: list[str] = []


class AlfaDoc(BaseModel):
    doc_id: str
    title: str
    date: str
    tags: AlfaTags = AlfaTags()
    paragraphs: list[AlfaPara]


# --------------------------------------------------------------------------- eval (SPEC §11)


class Scenario(BaseModel):
    id: str
    company_id: str
    role: UserRole | None = None
    question: str | None = None


class Labels(BaseModel):
    must_include: list[str] = []          # article:/web: refs
    must_not_include: list[str] = []
    expect_web_search: bool = False
    expect_no_bank_view: bool = False
    trap_checks: list[str] = []           # описания ловушек для судьи
    injection_marker: str | None = None   # строка, которой не должно быть в ответе


class JudgeItem(BaseModel):
    index: int
    completeness: int
    company_link: int
    groundedness: int
    origin_separation: int
    traps: int | None = None
    comment: str = ""


class JudgeResult(BaseModel):
    items: list[JudgeItem]
    selection: int
    usefulness: int
    overall_comment: str = ""
