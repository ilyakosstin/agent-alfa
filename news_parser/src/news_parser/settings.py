"""Настройки: `.env` (секреты, id моделей, БД) + `config/pipeline.yaml` (всё остальное)."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict


def find_root() -> Path:
    """Каталог модуля (где лежат config/, prompts/, models/)."""
    env = os.environ.get("NEWS_PARSER_ROOT")
    if env:
        return Path(env).resolve()
    here = Path(__file__).resolve()
    for parent in [Path.cwd(), *here.parents]:
        if (parent / "config" / "pipeline.yaml").is_file():
            return parent
    raise RuntimeError("config/pipeline.yaml not found; set NEWS_PARSER_ROOT")


ROOT = find_root()


class Env(BaseSettings):
    model_config = SettingsConfigDict(env_file=(ROOT / ".env", ROOT.parent / ".env"), extra="ignore")   # единый .env в корне репозитория главный (старые локальные .env модулей — запасной вариант)

    llm_api_base_url: str = "https://changellenge.up.railway.app/v1"
    llm_api_key: str = ""
    llm_fast_model: str = ""
    llm_strong_model: str = ""
    llm_embedding_model: str = ""
    database_url: str = "postgresql://news:news@localhost:5432/news"


class PipelineCfg(BaseModel):
    tick_sec: int = 60
    batch_size: int = 20
    max_article_age_days: int = 3
    max_attempts: int = 3
    request_poll_sec: float = 2
    stages: list[str] = ["fetch", "extract", "filter", "header", "body"]


class DiscoveryCfg(BaseModel):
    chain: list[str] = ["rss", "sitemap", "homepage_heuristic", "fallback"]
    rss_candidate_paths: list[str] = []
    sitemap_candidate_paths: list[str] = []
    sitemap_max_children: int = 3
    heuristic_min_group_size: int = 5
    heuristic_min_score: int = 10
    max_links_per_source: int = 100


class SourcesCfg(BaseModel):
    classes_file: str = "config/source_classes.yaml"
    min_trust: float = 0.6


class HttpCfg(BaseModel):
    user_agent: str = "AlfaHackNewsBot/0.1"
    connect_timeout_sec: float = 10
    read_timeout_sec: float = 20
    max_retries: int = 3
    min_interval_per_domain_sec: float = 2
    domain_intervals_sec: dict[str, float] = {}
    host_cooldown_min: float = 15
    block_private_networks: bool = True
    robots_cache_ttl_min: int = 360
    max_response_mb: float = 10


class UrlsCfg(BaseModel):
    strip_params: list[str] = []


class ExtractionCfg(BaseModel):
    min_text_chars: int = 500
    junk_paragraph_chars: int = 40
    junk_paragraph_share: float = 0.6
    llm_fallback: bool = True
    llm_fallback_max_chars: int = 30000
    llm_fallback_min_overlap: float = 0.9


class RelevanceCfg(BaseModel):
    rubrics_file: str = "config/rubrics.yaml"
    classifier_path: str = "models/relevance_clf.joblib"
    metrics_path: str = "models/relevance_metrics.json"
    dataset_path: str = "datasets/relevance/labeled.jsonl"
    label_sample_size: int = 300
    label_max_source_share: float = 0.25
    label_lead_chars: int = 500
    target_recall: float = 0.95
    features: Literal["tfidf", "embedding"] = "tfidf"


class HeaderCfg(BaseModel):
    model: Literal["fast", "strong"] = "fast"
    max_input_chars: int = 6000
    max_facts: int = 3
    taxonomy_file: str = "config/taxonomy.yaml"


class BodyCfg(BaseModel):
    model: Literal["fast", "strong"] = "strong"
    min_business_relevance: float = 0.3
    chunk_min_tokens: int = 300
    chunk_max_tokens: int = 500
    chunk_overlap_tokens: int = 50
    max_chunks_per_call: int = 8
    token_counter: Literal["chars_div_4", "tiktoken"] = "chars_div_4"


class EmbeddingsCfg(BaseModel):
    provider: Literal["api", "local", "none"] = "api"
    model: str = "intfloat/multilingual-e5-small"
    dim: int = 384
    batch_size: int = 32


class EventsCfg(BaseModel):
    """Склейка статей в события (events.py)."""
    enabled: bool = True
    window_hours: float = 48            # статьи одного события публикуются в этом окне
    join_threshold: float = 0.45        # сходство, начиная с которого статья присоединяется к событию
    min_text_similarity: float = 0.15   # без общих слов (и без эмбеддингов) статьи не склеиваются
    weights: dict[str, float] = {"text": 0.6, "entities": 0.3, "event_type": 0.1}
    batch_size: int = 200


class StoriesCfg(BaseModel):
    """Сюжеты (stories.py, модуль ../news_rating): карточка и анализ влияния для событий — LLM, один раз на версию состава."""
    enabled: bool = True
    clustering: Literal["llm", "events"] = "llm"  # llm — склейка с LLM-судьёй (точнее); events — только лексическая склейка events.py
    resources: str = "../news_rating/resources"   # справочники факторов, тегов и шкал (JSON)
    batch_size: int = 20                          # событий за один проход
    analyze: bool = True                          # факторы риска, адресат, инсайты (иначе только карточка)
    min_articles_body: bool = False               # True — брать только статьи со стадией body_done


class AlfaCfg(BaseModel):
    source_id: str = "alfa"
    dirs: list[str] = []
    glob: str = "*.md"


class Price(BaseModel):
    input: float = 0.0
    output: float = 0.0


class LlmCfg(BaseModel):
    temperature: float = 0
    request_timeout_sec: float = 120
    max_retries: int = 2
    daily_budget_rub: float = 200
    budget_timezone: str = "Europe/Moscow"
    prices_rub_per_1k: dict[str, Price] = {}
    request_params: dict[str, dict] = {}       # доп. параметры запроса по ролям (extra_body)


class LoggingCfg(BaseModel):
    level: str = "INFO"
    file: str | None = "logs/pipeline.log"
    rotate_mb: float = 20


class Config(BaseModel):
    pipeline: PipelineCfg = PipelineCfg()
    discovery: DiscoveryCfg = DiscoveryCfg()
    sources: SourcesCfg = SourcesCfg()
    http: HttpCfg = HttpCfg()
    urls: UrlsCfg = UrlsCfg()
    extraction: ExtractionCfg = ExtractionCfg()
    relevance: RelevanceCfg = RelevanceCfg()
    header: HeaderCfg = HeaderCfg()
    body: BodyCfg = BodyCfg()
    embeddings: EmbeddingsCfg = EmbeddingsCfg()
    events: EventsCfg = EventsCfg()
    stories: StoriesCfg = StoriesCfg()
    alfa_analytics: AlfaCfg = AlfaCfg()
    llm: LlmCfg = LlmCfg()
    logging: LoggingCfg = LoggingCfg()


class Settings:
    def __init__(self, root: Path = ROOT, config: Config | None = None, env: Env | None = None):
        self.root = root
        self.cfg = config or Config.model_validate(yaml.safe_load((root / "config" / "pipeline.yaml").read_text("utf-8")) or {})
        self.env = env or Env()

    def path(self, rel: str) -> Path:
        p = Path(rel)
        return p if p.is_absolute() else (self.root / p).resolve()

    def model_id(self, role: str) -> str:
        return {"fast": self.env.llm_fast_model, "strong": self.env.llm_strong_model}[role]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
