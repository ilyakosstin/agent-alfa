"""Рейтинг сюжетов под бизнес в агенте (../news_rating): наборы данных, сервисы, фоновые задачи с лентой событий для дашборда.

Набор данных (dataset) = источник статей/сюжетов + источник анкет компаний + свой каталог артефактов runs/rating/<id>/:
  rating_mock — мок-статьи news_rating (84 статьи, без event_id: склейка с LLM-судьёй) и компании B1–B6;
  agent       — лента агента (news.source: mock | api), компании агента (база компаний, store.py);
  parser      — готовые сюжеты сервиса news_parser (GET /api/v1/stories), компании агента.
"""
from __future__ import annotations

import json
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from news_rating import PACKAGE_ROOT as RATING_ROOT
from news_rating.models import Article as RArticle
from news_rating.observer import Observer
from news_rating.service import RatingService, load_articles
from news_rating.store_api import ApiStoryStore

from .config import ROOT, Config, Env
from .schemas import Article as AgentArticle

HORIZON = {"immediate": "operative", "months": "tactical", "long_term": "strategic"}
STUB_DIR = RATING_ROOT / "mock" / "llm_stub"


def to_rating_article(a: AgentArticle) -> RArticle:
    """Статья ленты агента (формат news_parser) → статья news_rating. event_id ленты превращается в псевдо-сущность: склейка объединит их."""
    h = a.header
    ents = [{"name": f"event:{a.event_id}", "type": "event"}] if a.event_id else []
    return RArticle.model_validate({
        "id": a.id, "url": a.url, "source": {"id": a.source, "name": a.source, "type": a.source_type, "trust": a.trust},
        "is_alfa_analytics": a.source_type == "alfa_analytics", "title": a.title, "description": h.summary if h else None,
        "published_at": a.published_at, "summary": h.summary if h else None, "event_type": h.event_type if h else None,
        "horizon": HORIZON.get(h.horizon, None) if h else None, "entities": ents,
        "facts": [{"text": f.text, "quote": f.quote, "kind": f.kind} for f in a.facts], "text": a.text})


def _slug(s: str) -> str:
    return re.sub(r"[^\w]+", "_", s, flags=re.U).strip("_")[:40] or "x"


@dataclass
class DatasetInfo:
    id: str
    title: str
    description: str
    mode: str                      # builder — сюжеты строим здесь | parser — готовые сюжеты news_parser
    has_expectations: bool = False


DATASETS = [
    DatasetInfo("rating_mock", "Мок-данные news_rating", "84 мок-статьи (без event_id) и компании B1–B6: показывает склейку статей в сюжеты и оценку; есть эталонная разметка.",
                "builder", True),
    DatasetInfo("agent", "Лента агента", "Статьи ленты агента (news.source) и компании агента; event_id ленты используется как подсказка склейки.", "builder"),
    DatasetInfo("parser", "Сюжеты news_parser", "Готовые сюжеты сервиса news_parser (GET /api/v1/stories): склейка и анализ влияния выполнены в парсере; здесь — профили и оценка.", "parser"),
]
BY_ID = {d.id: d for d in DATASETS}


class Job:
    def __init__(self, job_id: str, dataset: str, kind: str, params: dict, dir_: Path):
        self.id, self.dataset, self.kind, self.params, self.dir = job_id, dataset, kind, params, dir_
        self.events: list[dict] = []
        self.status = "running"
        self.created = datetime.now().isoformat(timespec="seconds")
        self.finished: str | None = None
        self.summary: dict = {}
        self.lock = threading.Lock()
        dir_.mkdir(parents=True, exist_ok=True)

    def emit(self, ev: dict) -> None:
        with self.lock:
            rec = {"i": len(self.events), "ts": datetime.fromtimestamp(ev.get("ts", time.time())).isoformat(timespec="seconds"),
                   "kind": ev["kind"], "level": ev.get("level", "info"), "msg": ev["msg"], "data": ev.get("data") or {}}
            self.events.append(rec)
            with (self.dir / "events.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")

    def meta(self) -> dict:
        return {"job_id": self.id, "dataset": self.dataset, "kind": self.kind, "params": self.params, "status": self.status, "created": self.created,
                "finished": self.finished, "summary": self.summary, "events_total": len(self.events)}

    def save(self) -> None:
        (self.dir / "job.json").write_text(json.dumps(self.meta(), ensure_ascii=False, indent=1), encoding="utf-8")


class RatingHub:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.jobs: dict[str, Job] = {}
        self._busy: dict[str, str] = {}
        self._lock = threading.Lock()

    # --- пути и конфигурация ------------------------------------------------------------------------------
    @property
    def root(self) -> Path:
        p = Path(self.cfg.rating.var)
        return p if p.is_absolute() else ROOT / p

    def var(self, ds: str) -> Path:
        return self.root / ds

    def llm_configured(self) -> bool:
        e = Env()
        return bool(e.llm_api_key and e.llm_api_key != "changeme" and e.llm_strong_model and e.llm_api_base_url)

    def llm_mode(self, requested: str | None = None) -> str:
        m = requested or self.cfg.rating.llm
        if m == "auto":
            return "live" if self.llm_configured() else "replay"
        if m == "live" and not self.llm_configured():
            return "replay"
        return m

    def news_now(self) -> datetime:
        from .agent import now_for
        return now_for(self.cfg)

    # --- сервис -------------------------------------------------------------------------------------------
    def service(self, ds: str, obs: Observer | None = None, llm: str | None = None) -> RatingService:
        if ds not in BY_ID:
            raise KeyError(ds)
        e = Env()
        env = {"LLM_API_BASE_URL": e.llm_api_base_url, "LLM_API_KEY": e.llm_api_key, "LLM_FAST_MODEL": e.llm_fast_model, "LLM_STRONG_MODEL": e.llm_strong_model}
        story_store = None
        if ds == "parser":
            a = self.cfg.news.api
            story_store = ApiStoryStore(a.host, a.port, a.scheme)
        now = self.news_now() if ds in ("agent", "parser") else datetime.fromisoformat("2026-10-24T09:00:00+03:00")
        return RatingService.create(resources=self.cfg.rating_resources, var=self.var(ds), llm_mode=self.llm_mode(llm), env=env, embedder=self.cfg.rating.embedder,
                                    obs=obs or Observer(), now=now, story_store=story_store, replay_dirs=[STUB_DIR])

    # --- источники данных ---------------------------------------------------------------------------------
    def articles(self, ds: str) -> list[RArticle]:
        if ds == "rating_mock":
            return load_articles(RATING_ROOT / "mock" / "articles.json")
        if ds == "agent":
            from .agent import make_news
            news = make_news(self.cfg, self.news_now())
            return [to_rating_article(a) for a in news.all() if getattr(a, "kind", "article") == "article" and a.header is not None]
        return []

    def answers(self, ds: str) -> dict[str, dict]:
        """company_id → {"name", "answers"}: мок-анкеты news_rating или анкеты компаний из базы агента (store.py)."""
        out: dict[str, dict] = {}
        if ds == "rating_mock":
            for f in sorted((RATING_ROOT / "mock" / "answers").glob("*.json")):
                d = json.loads(f.read_text("utf-8"))
                out[d["company_id"]] = {"name": d.get("name", ""), "answers": d["answers"]}
            return out
        from .store import get_store
        return get_store(self.cfg).answers()

    def expectations(self, ds: str) -> dict | None:
        if ds != "rating_mock":
            return None
        return json.loads((RATING_ROOT / "mock" / "expectations.json").read_text("utf-8"))

    # --- задачи -------------------------------------------------------------------------------------------
    def start(self, ds: str, kind: str, params: dict | None = None) -> Job:
        params = params or {}
        if ds not in BY_ID:
            raise KeyError(ds)
        allowed = {"builder": {"onboard", "ingest", "analyze", "rate", "pipeline", "reset"}, "parser": {"onboard", "rate", "pipeline", "reset"}}[BY_ID[ds].mode]
        if kind not in allowed:
            raise ValueError(f"для набора {ds} доступны задачи: {', '.join(sorted(allowed))}")
        with self._lock:
            if ds in self._busy:
                raise RuntimeError(f"в наборе {ds} уже выполняется задача {self._busy[ds]}")
            jid = f"{datetime.now():%Y%m%d_%H%M%S}_{ds}_{kind}_{uuid.uuid4().hex[:4]}"
            self._busy[ds] = jid
        job = Job(jid, ds, kind, params, self.root / "_jobs" / jid)
        self.jobs[jid] = job
        threading.Thread(target=self._run, args=(job,), daemon=True).start()
        return job

    def busy(self, ds: str) -> str | None:
        return self._busy.get(ds)

    def claim(self, ds: str, label: str) -> bool:
        """Занять набор данных (фоновый конвейер) — чтобы не пересечься с ручной задачей дашборда."""
        with self._lock:
            if ds in self._busy:
                return False
            self._busy[ds] = label
            return True

    def release(self, ds: str) -> None:
        with self._lock:
            self._busy.pop(ds, None)

    def _run(self, job: Job) -> None:
        job.save()
        try:
            job.emit({"kind": "status", "msg": f"задача {job.kind} запущена (LLM: {self.llm_mode(job.params.get('llm'))})", "data": {"status": "running"}})
            svc = self.service(job.dataset, Observer(job.emit), job.params.get("llm"))
            job.summary = self._dispatch(svc, job)
            job.summary["llm"] = svc.llm.summary() if svc.llm else None
            job.status = "done"
        except Exception as e:  # noqa: BLE001
            job.status = "error"
            job.summary = {"error": f"{type(e).__name__}: {e}"}
            job.emit({"kind": "error", "level": "error", "msg": f"{type(e).__name__}: {e}"})
        finally:
            job.finished = datetime.now().isoformat(timespec="seconds")
            job.emit({"kind": "status", "msg": job.status, "data": {"status": job.status}})
            job.save()
            with self._lock:
                self._busy.pop(job.dataset, None)

    def _dispatch(self, svc: RatingService, job: Job) -> dict:
        ds, p = job.dataset, job.params
        if job.kind == "reset":
            svc.reset(p.get("scope", "all"))
            if p.get("scope", "all") == "all":
                for pr in svc.store.list_profiles():
                    (svc.store.profiles_dir / f"{pr.company_id}.json").unlink(missing_ok=True)
            return {"reset": p.get("scope", "all")}
        out: dict[str, Any] = {}
        if job.kind in ("onboard", "pipeline"):
            out["onboarded"] = self._onboard(svc, ds, p, only_missing=(job.kind == "pipeline"))
        if job.kind in ("ingest", "pipeline") and BY_ID[ds].mode == "builder":
            out["ingest"] = self._ingest(svc, ds)
        if job.kind in ("analyze", "pipeline") and BY_ID[ds].mode == "builder":
            out["analyzed"] = len(svc.analyze(force=bool(p.get("force"))))
        if job.kind in ("rate", "pipeline"):
            ids = p.get("company_ids") or [pr.company_id for pr in svc.store.list_profiles()]
            out["rated"] = {}
            for cid in ids:
                rs = svc.rate_company(cid, force=bool(p.get("force")))
                out["rated"][cid] = {"n": len(rs), "critical": sum(r.tier == "critical" for r in rs), "shown": sum(r.tier == "shown" for r in rs)}
        return out

    def _onboard(self, svc: RatingService, ds: str, p: dict, only_missing: bool) -> list[str]:
        done = []
        if p.get("company"):                                  # произвольная компания из формы анкеты
            c = p["company"]
            svc.onboard(c["company_id"], c["answers"], c.get("name", ""))
            return [c["company_id"]]
        src = self.answers(ds)
        for cid in (p.get("company_ids") or list(src)):
            if cid not in src:
                continue
            prof = svc.store.get_profile(cid)
            if only_missing and prof and prof.answers == src[cid]["answers"] and prof.name == src[cid]["name"]:
                continue                                       # профиль есть и анкета не менялась
            svc.onboard(cid, src[cid]["answers"], src[cid]["name"])
            done.append(cid)
        return done

    def _ingest(self, svc: RatingService, ds: str) -> dict:
        arts = self.articles(ds)
        grouped = {}
        for a in arts:
            ev = next((e.name for e in a.entities if e.type == "event"), None)
            if ev:
                grouped.setdefault(ev, []).append(a)
        sb = svc.stories
        n_group = 0
        for ev, items in grouped.items():                    # событие уже задано лентой — склейка не нужна
            sid = f"st_{_slug(ev)}"
            sb.from_group(sid, items, previous=svc.store.stories.get_story(sid))
            n_group += 1
        grouped_ids = {a.id for v in grouped.values() for a in v}
        rest = [a for a in arts if a.id not in grouped_ids]
        log = sb.ingest(rest, build_cards=False) if rest else []
        sb.build_dirty_cards(workers=svc.workers)
        return {"articles": len(arts), "grouped_by_event_id": n_group, "clustered": len(rest), "stories": len(svc.store.stories.list_stories())}


_hub: RatingHub | None = None


def get_hub(cfg: Config) -> RatingHub:
    global _hub
    if _hub is None or _hub.cfg is not cfg:
        _hub = RatingHub(cfg)
    return _hub
