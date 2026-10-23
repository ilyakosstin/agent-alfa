"""Загрузка config.yaml, scoring.yaml и .env."""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel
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


class Config(BaseModel):
    mock: MockCfg
    company: CompanyCfg = CompanyCfg()
    news: NewsCfg = NewsCfg()
    alfa_kb: AlfaCfg = AlfaCfg()
    models: ModelsCfg = ModelsCfg()
    model_settings: ModelSettingsCfg = ModelSettingsCfg()
    limits: LimitsCfg = LimitsCfg()
    pricing: PricingCfg = PricingCfg()
    digest: DigestCfg = DigestCfg()
    scoring_file: str = "scoring.yaml"
    trace: TraceCfg = TraceCfg()

    @property
    def data_dir(self) -> Path:
        return ROOT / self.mock.data_dir

    @property
    def runs_dir(self) -> Path:
        return ROOT / self.trace.dir


class Env(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")
    llm_api_base_url: str = ""
    llm_api_key: str = ""
    llm_fast_model: str = ""
    llm_strong_model: str = ""
    llm_judge_model: str = ""

    def model_id(self, role: str) -> str:
        return {"fast": self.llm_fast_model, "strong": self.llm_strong_model, "judge": self.llm_judge_model}[role]


def load_config(path: str | Path | None = None) -> Config:
    p = Path(path or os.environ.get("AGENT_CONFIG") or ROOT / "config.yaml")
    return Config.model_validate(yaml.safe_load(p.read_text(encoding="utf-8")))


def load_scoring(cfg: Config) -> dict:
    return yaml.safe_load((ROOT / cfg.scoring_file).read_text(encoding="utf-8"))
