"""Фасад модуля: онбординг, сюжеты, анализ влияния, расчёт релевантности. Используют CLI, агент и news_parser."""
from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from . import DEFAULT_RESOURCES, DEFAULT_VAR, PACKAGE_ROOT
from .embeddings import Embedder, make_embedder
from .impact import ImpactAnalyzer
from .llm import Backend, Budget, Llm, OpenAIBackend
from .models import Article, BusinessProfile, RelevanceResult, Story
from .observer import NULL, Observer
from .onboard import build_profile
from .relevance import Rater
from .resources import Resources
from .stories import StoryBuilder
from .store import Store
from .tags import Idf


def load_env_file(path: Path | None) -> dict[str, str]:
    env: dict[str, str] = {}
    if path and Path(path).exists():
        for line in Path(path).read_text("utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"')
    return env


def load_articles(path: Path) -> list[Article]:
    return [Article.model_validate(x) for x in json.loads(Path(path).read_text("utf-8"))]


class RatingService:
    def __init__(self, res: Resources, store: Store, llm: Llm | None, embedder: Embedder | None, obs: Observer = NULL, now: datetime | None = None):
        self.res, self.store, self.llm, self.emb, self.obs, self.now = res, store, llm, embedder, obs, now
        self.workers = res.scoring["llm"].get("max_workers", 4)

    @classmethod
    def create(cls, *, resources: Path | None = None, var: Path | None = None, llm_mode: str = "off", env: dict[str, str] | None = None,
               env_file: Path | None = None, embedder: str | None = None, obs: Observer = NULL, now: datetime | None = None,
               story_store=None, backend: Backend | None = None, replay_dirs: Iterable[Path] = (), prompts_dir: Path | None = None) -> "RatingService":
        """llm_mode: live — настоящая модель (ключ из env/env_file), с записью в кэш; replay — только записанные ответы; off — без LLM."""
        res = Resources.load(resources or DEFAULT_RESOURCES)
        errs = res.validate()
        if errs:
            raise ValueError("справочники невалидны:\n" + "\n".join(errs[:10]))
        var = Path(var or DEFAULT_VAR)
        store = Store(var, story_store)
        e = {**load_env_file(env_file), **(env or {})}
        sp = res.scoring["tag_channel"]["special"]
        prov = embedder or sp.get("embedder", "hash")
        emb = make_embedder(prov, dim=e.get("EMBEDDING_DIM") and int(e["EMBEDDING_DIM"]) or 384, cache_dir=var / "embeddings_cache",
                            env={"base_url": e.get("LLM_API_BASE_URL", ""), "api_key": e.get("LLM_API_KEY", ""), "model": e.get("LLM_EMBEDDING_MODEL", "")})
        llm: Llm | None = None
        if llm_mode != "off" or backend is not None:
            be = backend
            if be is None and llm_mode == "live":
                be = OpenAIBackend.from_env({k: v for k, v in e.items() if k.startswith("LLM_")})
            llm = Llm(be, res, cache_dir=var / "llm_cache", journal=var / "llm_calls.jsonl", budget=Budget(res.scoring["llm"]["daily_budget_rub"], var / "budget.json"),
                      observer=obs, replay_only=(llm_mode == "replay" and be is None), read_dirs=[Path(p) for p in replay_dirs], prompts_dir=prompts_dir)
        return cls(res, store, llm, emb, obs, now)

    # --- составные части -------------------------------------------------------------------------------
    @property
    def stories(self) -> StoryBuilder:
        return StoryBuilder(self.res, self.store.stories, self.emb, self.llm, self.obs)

    @property
    def impact(self) -> ImpactAnalyzer:
        return ImpactAnalyzer(self.res, self.store.stories, self.emb, self.llm, self.obs)

    @property
    def rater(self) -> Rater:
        return Rater(self.res, self.store, self.llm, self.emb, self.obs, self.now)

    # --- операции --------------------------------------------------------------------------------------
    def onboard(self, company_id: str, answers: dict[str, Any], name: str = "") -> BusinessProfile:
        prev = self.store.get_profile(company_id)
        p = build_profile(self.res, company_id, answers, name=name, llm=self.llm, embedder=self.emb, prev=prev, obs=self.obs)
        self.store.save_profile(p)
        self.store.clear_results(company_id)       # старые оценки относятся к прежнему профилю
        return p

    def ingest(self, articles: list[Article]) -> list[dict]:
        self.obs.emit("stage", f"склейка: {len(articles)} статей", stage="ingest", total=len(articles))
        log = self.stories.ingest(articles)
        self.obs.emit("stage", f"склейка завершена: сюжетов {len(self.store.stories.list_stories())}", stage="ingest_done")
        return log

    def analyze(self, force: bool = False) -> list[str]:
        self.obs.emit("stage", "анализ влияния сюжетов (факторы, адресат, инсайты)", stage="analyze")
        ids = self.impact.analyze_all(force=force, workers=self.workers)
        self.obs.emit("stage", f"анализ завершён: {len(ids)} сюжетов", stage="analyze_done", stories=ids)
        return ids

    def idf(self) -> Idf:
        profiles = self.store.list_profiles()
        return Idf.build(self.res.tree, [{t.tag for t in p.tags} for p in profiles], self.res.scoring["tag_channel"].get("idf_min_companies", 10))

    def rate_company(self, company_id: str, story_ids: list[str] | None = None, *, force: bool = False, use_llm: bool = True) -> list[RelevanceResult]:
        prof = self.store.get_profile(company_id)
        if prof is None:
            raise KeyError(f"профиль {company_id} не найден — сначала onboard")
        stories = [s for s in self.store.stories.list_stories() if s.card_version > 0 and (not story_ids or s.story_id in story_ids)]
        stories = [s for s in stories if s.analyzed_version is not None]
        self.obs.emit("stage", f"оценка {company_id}: {len(stories)} сюжетов", stage="rate", company=company_id, total=len(stories))
        idf, rater = self.idf(), self.rater
        with ThreadPoolExecutor(self.workers) as ex:
            out = list(ex.map(lambda s: rater.rate(s, prof, idf, use_llm=use_llm, force=force), stories))
        out.sort(key=lambda r: (-r.rank, -r.S))
        self.obs.emit("stage", f"оценка {company_id} завершена: critical={sum(r.tier == 'critical' for r in out)}, shown={sum(r.tier == 'shown' for r in out)}",
                      stage="rate_done", company=company_id)
        return out

    def score_story(self, story_id: str, company_id: str, *, force: bool = False, use_llm: bool = True) -> RelevanceResult:
        prof, story = self.store.get_profile(company_id), self.store.stories.get_story(story_id)
        if prof is None or story is None:
            raise KeyError("профиль или сюжет не найден")
        return self.rater.rate(story, prof, self.idf(), use_llm=use_llm, force=force)

    def select(self, results: list[RelevanceResult], k: int) -> list[RelevanceResult]:
        """critical — всегда; shown — не больше k в порядке rank (SPEC §12.4)."""
        crit = [r for r in results if r.tier == "critical"]
        shown = sorted([r for r in results if r.tier == "shown"], key=lambda r: -r.rank)
        return sorted(crit + shown[: max(0, k - len(crit))] if k > len(crit) else crit, key=lambda r: -r.rank)

    def reset(self, what: str = "all") -> None:
        if what in ("all", "stories"):
            self.store.stories.clear() if hasattr(self.store.stories, "clear") else None
        if what in ("all", "results"):
            self.store.clear_results()
