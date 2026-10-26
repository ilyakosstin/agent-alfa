"""Загрузка config.yaml, scoring.yaml и .env."""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]  # agent/


class MockCfg(BaseModel):
    enabled: bool = True
    now: datetime
    data_dir: str = "mock_data"


class NewsApiCfg(BaseModel):
    host: str = "localhost"           # адрес и порт сервиса ../news_parser (uvicorn news_parser.api:app)
    port: int = 8000
    scheme: Literal["http", "https"] = "http"
    window_days: int = 14             # как глубоко в прошлое брать ленту
    max_articles: int = 200
    timeout_sec: float = 30
    use_real_now: bool = True         # «сейчас» = системное время (в ленте живые даты), а не mock.now


class NewsCfg(BaseModel):
    source: Literal["mock", "api"] = "mock"
    api: NewsApiCfg = NewsApiCfg()


class CompanyCfg(BaseModel):
    view: Literal["facts", "narrative", "tags", "raw"] = "facts"
    allow_view_override: bool = True


class RagCfg(BaseModel):
    root: str = "../rag"
    rerank: bool = True               # LLM-реранкинг кандидатов (точнее, но ~14 с и ~0,07 ₽ на запрос)


class AlfaCfg(BaseModel):
    # rag — ../rag с LLM-переформулировкой запроса; rag_bm25 — тот же индекс без LLM (BM25 + векторы)
    source: Literal["mock", "real", "both", "rag", "rag_bm25"] = "mock"
    rag: RagCfg = RagCfg()


class MacroCfg(BaseModel):
    # off — эластичностей нет: get_sector_sensitivity отвечает no_data, скоринг учитывает только подверженность
    #       (кредит/лизинг → ставка, ВЭД → курс). illustrative — mock_data/macro/elasticities.csv (придуманные
    #       значения, только для разработки, в выдаче помечаются). verified — файл с посчитанными оценками (см. TODO.md).
    elasticities: Literal["off", "illustrative", "verified"] = "off"
    # auto — снимок макро из mock_data только при news.source=mock (согласован с мок-лентой);
    # при живой ленте мок-снимок противоречил бы новостям, поэтому инструмент отвечает no_data.
    snapshot: Literal["auto", "mock", "off"] = "auto"


class ModelsCfg(BaseModel):
    agent: str = "strong"
    helper: str = "fast"
    judge: str = "judge"
    agent_id: str | None = None       # явный id модели агента вместо LLM_STRONG_MODEL из .env


class ModelSettingsCfg(BaseModel):
    max_tokens: int | None = 16384    # лимит токенов ОДНОГО ответа модели; None — по умолчанию провайдера
    temperature: float | None = None


class LimitsCfg(BaseModel):
    max_requests: int = 25
    max_tool_calls: int = 40
    max_web_searches: int = 5
    max_web_fetches: int = 8
    max_output_retries: int = 2
    daily_budget_rub: float = 250        # доля агента в общем ключе 500 ₽/сутки (SPEC §3)


class PricingCfg(BaseModel):
    rub_per_1m_input: float = 20.0
    rub_per_1m_output: float = 60.0


class DigestCfg(BaseModel):
    window_days: int = 7
    max_items: int = 5
    min_importance: float = 0.35


class TraceCfg(BaseModel):
    dir: str = "runs"


class DatasetCfg(BaseModel):
    dir: str = "../data"              # CSV кейса (в git не коммитятся); путь относительно agent/


class RatingCfg(BaseModel):
    """Рейтинг сюжетов под бизнес (../news_rating): теги, векторы факторов риска, инсайты."""
    enabled: bool = True
    resources: str = "../news_rating/resources"   # справочники (JSON): факторы, теги, шкалы, анкета, параметры
    var: str = "runs/rating"                      # артефакты: профили, сюжеты, оценки, кэш LLM, журнал вызовов
    llm: Literal["auto", "live", "replay", "off"] = "auto"   # auto: настоящая модель, если настроен ключ; иначе записанные ответы
    embedder: str = "hash"                        # hash | local | api | none (SPECIAL и склейка сюжетов)
    tool_dataset: Literal["agent", "parser"] = "agent"   # набор данных для инструмента агента rated_stories
    blend: float = 0.5                            # доля оценки сюжета S в «кодовой» части важности пункта дайджеста (0 — не использовать)


class PipelineCfg(BaseModel):
    """Фоновая (асинхронная) обработка новостей под бизнес: рейтинг → быстрый анализ агентом → уведомления. Меняется из панели (/pipeline)."""
    enabled: bool = False                  # главный выключатель: false — фоновые циклы не запускаются (ручной запуск из панели остаётся)
    interval_sec: int = 300                # пауза между циклами
    startup_delay_sec: int = 20            # первый цикл после старта сервера
    only_on_changes: bool = True           # пропускать этапы анализа, если сюжеты и профили не менялись
    dataset: Literal["parser", "agent"] = "parser"   # parser — готовые сюжеты news_parser; agent — сюжеты строятся из ленты агента
    companies: list[str] = []              # пусто — все компании, у которых есть анкета рейтинга
    stage_sync: bool = True                # этап 0: обновить сюжеты (для набора agent — склейка и анализ влияния) и профили
    stage_triage: bool = True              # этап 1: оценка сюжет × компания (теги, факторы риска, инсайты)
    stage_quick: bool = True               # этап 2: быстрый анализ лучших сюжетов одним агентом с базой знаний Альфы
    stage_notify: bool = True              # уведомления о сюжетах выше порога
    triage_llm: Literal["auto", "live", "replay", "off"] = "auto"   # ИИ-проверка пары «сюжет × компания» в оценке
    quick_agent: Literal["auto", "llm", "stub", "off"] = "auto"      # auto: LLM, если настроен ключ, иначе заглушка
    keep_threshold: float = 0.4            # ниже — сюжет в ленте компании не хранится
    analyze_threshold: float = 0.65        # S ≥ порога — сюжет идёт в быстрый анализ
    notify_threshold: float = 0.95         # S ≥ порога — уведомление пользователю
    max_agents: int = Field(1, ge=1, le=3)  # сколько агентов одновременно делают первичную (быструю) обработку новостей (1–3)
    max_total_agents: int = Field(5, ge=1)  # потолок всех агентов одновременно: фоновые + глубокие agent run пользователей
    max_quick_per_company: int = 4         # сколько сюжетов анализировать за цикл на компанию
    max_companies_per_cycle: int = 10
    story_window_days: int = 14            # сюжеты старше не анализируются
    quick_tool_calls_per_story: int = 7    # лимит вызовов инструментов за быстрый прогон = 8 + это число × число сюжетов
    quick_max_requests: int = 14
    quick_alfa_source: Literal["inherit", "mock", "rag", "rag_bm25"] = "inherit"
    quick_web_search: bool = False         # быстрый режим без поиска в интернете
    daily_budget_rub: float = 100          # быстрые анализы останавливаются, когда агент за сутки потратил больше
    reanalyze_on_update: bool = True       # сюжет обновился (новые статьи) — повторить быстрый анализ


class Config(BaseModel):
    mock: MockCfg
    dataset: DatasetCfg = DatasetCfg()
    company: CompanyCfg = CompanyCfg()
    news: NewsCfg = NewsCfg()
    alfa_kb: AlfaCfg = AlfaCfg()
    macro: MacroCfg = MacroCfg()
    models: ModelsCfg = ModelsCfg()
    model_settings: ModelSettingsCfg = ModelSettingsCfg()
    limits: LimitsCfg = LimitsCfg()
    pricing: PricingCfg = PricingCfg()
    digest: DigestCfg = DigestCfg()
    scoring_file: str = "scoring.yaml"
    trace: TraceCfg = TraceCfg()
    rating: RatingCfg = RatingCfg()
    pipeline: PipelineCfg = PipelineCfg()

    @property
    def data_dir(self) -> Path:
        return ROOT / self.mock.data_dir

    @property
    def dataset_dir(self) -> Path:
        p = Path(os.environ.get("AGENT_DATASET_DIR") or self.dataset.dir)
        return p if p.is_absolute() else ROOT / p

    @property
    def rating_resources(self) -> Path:
        p = Path(self.rating.resources)
        return p if p.is_absolute() else (ROOT / p).resolve()

    @property
    def runs_dir(self) -> Path:
        return ROOT / self.trace.dir


class Env(BaseSettings):
    model_config = SettingsConfigDict(env_file=(ROOT / ".env", ROOT.parent / ".env"), extra="ignore")   # единый .env в корне репозитория главный (старые локальные .env модулей — запасной вариант)
    llm_api_base_url: str = ""
    llm_api_key: str = ""
    llm_fast_model: str = ""
    llm_strong_model: str = ""
    llm_judge_model: str = ""

    def model_id(self, role: str) -> str:
        return {"fast": self.llm_fast_model, "strong": self.llm_strong_model, "judge": self.llm_judge_model}[role]


# Переопределения из окружения (Docker: адрес news_parser и источники без отдельного config.yaml)
ENV_OVERRIDES = {"AGENT_NEWS_SOURCE": ("news", "source"), "AGENT_NEWS_HOST": ("news", "api", "host"),
                 "AGENT_NEWS_PORT": ("news", "api", "port"), "AGENT_ALFA_SOURCE": ("alfa_kb", "source"),
                 "AGENT_RATING_DATASET": ("rating", "tool_dataset"), "AGENT_RATING_LLM": ("rating", "llm"),
                 "AGENT_PIPELINE_ENABLED": ("pipeline", "enabled"), "AGENT_PIPELINE_INTERVAL": ("pipeline", "interval_sec"),
                 "AGENT_PIPELINE_DATASET": ("pipeline", "dataset")}


def load_config(path: str | Path | None = None) -> Config:
    p = Path(path or os.environ.get("AGENT_CONFIG") or ROOT / "config.yaml")
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    for var, keys in ENV_OVERRIDES.items():
        if os.environ.get(var):
            node = raw
            for k in keys[:-1]:
                node = node.setdefault(k, {})
            node[keys[-1]] = os.environ[var]
    return Config.model_validate(raw)


def load_scoring(cfg: Config) -> dict:
    return yaml.safe_load((ROOT / cfg.scoring_file).read_text(encoding="utf-8"))
