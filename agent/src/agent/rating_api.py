"""REST для дашборда: рейтинг сюжетов под бизнес (/api/rating/...). Данные читает из артефактов RatingHub; тяжёлое — фоновыми задачами."""
from __future__ import annotations

import asyncio
import hashlib
import json
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from news_rating.eval import evaluate
from news_rating.profile import validate_answers
from news_rating.tags_spec_runtime import TagsSpecUnavailable

from .config import Config
from .rating_hub import BY_ID, DATASETS, RatingHub, get_hub

router = APIRouter(prefix="/api/rating", tags=["rating"])
_cfg: Config | None = None


def init(cfg: Config) -> None:
    global _cfg
    _cfg = cfg


def hub() -> RatingHub:
    assert _cfg is not None
    return get_hub(_cfg)


def _ds(ds: str) -> str:
    if ds not in BY_ID:
        raise HTTPException(404, f"неизвестный набор данных {ds}")
    return ds


def _light(model: Any) -> dict:
    d = model.model_dump(mode="json")
    for k in ("embedding", "special_embeddings", "description_embedding"):
        if k in d:
            d[k] = None if k != "special_embeddings" else []
    if "special" in d:
        for sp in d["special"]:
            sp["embedding"] = None
    return d


def _svc(ds: str):
    return hub().service(_ds(ds), llm="off")


# --------------------------------------------------------------------------- справочники

@router.get("/resources")
def resources():
    svc = hub().service("rating_mock", llm="off")
    r = svc.res
    tags = [{**t, "depth": r.tree.depth(t["id"])} for t in r.tags_doc["tags"]]
    return {"factors": r.factors_doc, "tags": {**r.tags_doc, "tags": tags}, "scales": r.scales.data, "questionnaire": r.questionnaire,
            "scoring": r.scoring, "priors": r.priors, "hints": r.hints, "validation": r.validate(), "root": str(r.root)}


# --------------------------------------------------------------------------- наборы данных и обзор

@router.get("/datasets")
def datasets():
    h = hub()
    out = []
    for d in DATASETS:
        var = h.var(d.id)
        stories = len(list((var / "stories").glob("st_*.json"))) if d.mode == "builder" else None
        if d.mode == "parser":
            try:
                svc = h.service(d.id, llm="off")
                up = svc.store.stories.up()
                stories = len(svc.store.stories.list_stories()) if up else None
            except Exception:  # noqa: BLE001
                up = False
        else:
            up = True
        results = {p.name: len(list(p.glob("st_*.json"))) for p in (var / "results").glob("*")} if (var / "results").exists() else {}
        out.append({"id": d.id, "title": d.title, "description": d.description, "mode": d.mode, "has_expectations": d.has_expectations, "up": up,
                    "counts": {"articles": len(list((var / "articles").glob("*.json"))) if d.mode == "builder" else None, "stories": stories,
                               "analyzed": sum(1 for p in (var / "stories").glob("st_*.json") if json.loads(p.read_text("utf-8")).get("analyzed_version"))
                               if d.mode == "builder" and (var / "stories").exists() else None,
                               "profiles": len(list((var / "profiles").glob("*.json"))) if (var / "profiles").exists() else 0,
                               "results": results},
                    "busy_job": h.busy(d.id), "llm_mode": h.llm_mode()})
    return {"datasets": out, "llm_configured": h.llm_configured(), "llm_mode": h.llm_mode()}


@router.get("/{ds}/companies")
def companies(ds: str):
    h = hub()
    svc = _svc(ds)
    prof = {p.company_id: p for p in svc.store.list_profiles()}
    src = h.answers(ds)
    rows = []
    for cid in sorted(set(src) | set(prof)):
        p = prof.get(cid)
        rows.append({"id": cid, "name": (p.name if p and p.name else src.get(cid, {}).get("name", "")), "has_answers": cid in src, "has_profile": p is not None,
                     "profile_version": p.profile_version if p else None, "completeness": p.completeness if p else None,
                     "tags": len(p.tags) if p else None, "dependency": len(p.dependency) if p else None, "special": len(p.special) if p else None,
                     "flags": p.flags if p else [], "results": len(svc.store.list_results(cid)) if p else 0})
    return rows


@router.get("/{ds}/answers/{cid}")
def answers(ds: str, cid: str):
    a = hub().answers(_ds(ds)).get(cid)
    p = _svc(ds).store.get_profile(cid)
    if a is None and p is None:
        raise HTTPException(404, "нет ответов анкеты")
    return {"company_id": cid, "name": (a or {}).get("name") or (p.name if p else ""), "answers": (p.answers if p else None) or (a or {}).get("answers", {})}


@router.get("/{ds}/profiles/{cid}")
def profile(ds: str, cid: str):
    svc = _svc(ds)
    p = svc.store.get_profile(cid)
    if p is None:
        raise HTTPException(404, "профиль не построен — запустите онбординг")
    d = _light(p)
    d["tags_view"] = [{**t, "name": svc.res.tree.tags[t["tag"]]["name"], "facet": svc.res.tree.facet[t["tag"]]} for t in d["tags"]]
    d["dependency_view"] = sorted([{"factor": f, "name": svc.res.factors[f]["name"], "category": svc.res.factors[f]["category"], **v} for f, v in d["dependency"].items()],
                                  key=lambda x: (-x["level"], x["factor"]))
    return d


_tags_cache: dict[tuple, dict] = {}
_tags_jobs: dict[tuple, Future] = {}
_tags_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tags")      # NLI-модель одна на процесс: считаем по очереди
_tags_engine_box: dict[str, Any] = {}


def _tags_engine():
    """Движок тегов SPEC_tags.md — один на процесс: словарь, эмбеддинги и SPECIAL-кэш не пересоздаются на каждый запрос."""
    if "e" not in _tags_engine_box:
        _tags_engine_box["e"] = _svc("rating_mock").res.tags_spec()
    return _tags_engine_box["e"]


def _compute_tags(ds: str, cid: str, profile) -> dict:
    return _tags_engine().describe_company(profile)


def company_tags(ds: str, cid: str) -> dict:
    """Теги компании по SPEC_tags.md (мост от анкеты). Считает NLI-модель (секунды, а при холодном старте — десятки секунд),
    поэтому расчёт идёт в фоне: пока не готов, возвращается {"state": "pending"} и интерфейс опрашивает повторно."""
    p = _svc(ds).store.get_profile(cid)
    if p is None:
        raise HTTPException(404, "профиль не построен — запустите онбординг")
    key = (ds, cid, hashlib.sha1(p.model_dump_json().encode()).hexdigest())
    if key in _tags_cache:
        return {**_tags_cache[key], "state": "ready", "dataset": ds}
    job = _tags_jobs.get(key)
    if job is None:
        job = _tags_jobs[key] = _tags_pool.submit(_compute_tags, ds, cid, p)
    if not job.done():
        return {"state": "pending", "message": "Считаю теги: загружаются модели эмбеддингов и NLI, первый расчёт занимает до минуты", "dataset": ds}
    _tags_jobs.pop(key, None)
    try:
        _tags_cache[key] = job.result()
    except TagsSpecUnavailable as e:
        raise HTTPException(503, str(e)) from e
    except Exception as e:  # noqa: BLE001
        raise HTTPException(500, f"не удалось посчитать теги: {type(e).__name__}: {e}") from e
    return {**_tags_cache[key], "state": "ready", "dataset": ds}


def warm_tags() -> None:
    """Прогрев при старте сервера: модели и теги всех компаний с профилями считаются до первого открытия страницы."""
    def work() -> None:
        try:
            for d in DATASETS:
                if d.id == "rating_mock":
                    continue
                for f in sorted((hub().var(d.id) / "profiles").glob("*.json")):
                    company_tags(d.id, f.stem)                       # ставит расчёт в очередь
                    for job in list(_tags_jobs.values()):
                        job.result()
                    company_tags(d.id, f.stem)                       # забирает готовый результат в кэш
                break
        except Exception:  # noqa: BLE001 — прогрев необязателен
            pass
    threading.Thread(target=work, name="tags-warm", daemon=True).start()


@router.get("/{ds}/profiles/{cid}/tags")
def profile_tags(ds: str, cid: str):
    return company_tags(_ds(ds), cid)


@router.get("/tags_spec")
def tags_spec_dictionary():
    """Словарь фиксированных тегов новой системы (SPEC_tags.md §3)."""
    try:
        return _tags_engine().dictionary()
    except TagsSpecUnavailable as e:
        raise HTTPException(503, str(e)) from e


# --------------------------------------------------------------------------- сюжеты

def _story_brief(s: Any, res) -> dict:
    top = sorted(s.impact.items(), key=lambda kv: -kv[1].level)[:3]
    return {"story_id": s.story_id, "title": s.title, "lead": s.lead, "status": s.status, "event_type": s.event_type, "categories": s.categories,
            "n_articles": len(s.articles), "n_outlets": s.n_outlets, "certainty": s.certainty, "horizon": s.horizon, "first_seen": s.first_seen.isoformat(),
            "last_updated": s.last_updated.isoformat(), "card_version": s.card_version, "analyzed": s.analyzed_version == s.card_version and s.card_version > 0,
            "top_factors": [{"factor": f, "name": res.factors[f]["name"] if f in res.factors else f, "level": e.level} for f, e in top],
            "audience_scope": s.audience_scope, "n_insights": len(s.insights), "importance_prior": s.importance_prior, "flags": s.flags,
            "previous_story_id": s.previous_story_id}


@router.get("/{ds}/stories")
def stories(ds: str):
    svc = _svc(ds)
    ss = svc.store.stories.list_stories()
    return sorted([_story_brief(s, svc.res) for s in ss], key=lambda x: x["last_updated"], reverse=True)


@router.get("/{ds}/stories/{sid}/tags")
def story_tags(ds: str, sid: str):
    svc = _svc(ds)
    s = svc.store.stories.get_story(sid)
    if s is None:
        raise HTTPException(404, "сюжет не найден")
    try:
        return _tags_engine().describe_news(s)
    except TagsSpecUnavailable as e:
        raise HTTPException(503, str(e)) from e


@router.get("/{ds}/stories/{sid}")
def story(ds: str, sid: str):
    svc = _svc(ds)
    s = svc.store.stories.get_story(sid)
    if s is None:
        raise HTTPException(404, "сюжет не найден")
    d = _light(s)
    d["impact_view"] = sorted([{"factor": f, "name": svc.res.factors[f]["name"] if f in svc.res.factors else f,
                                "category": svc.res.factors[f]["category"] if f in svc.res.factors else "", **v} for f, v in d["impact"].items()],
                              key=lambda x: -x["level"])
    d["audience_view"] = [[{**it, "name": svc.res.tree.tags[it["tag"]]["name"] if it["tag"] in svc.res.tree.tags else it["tag"]} for it in cl] for cl in s.audience]
    arts = []
    for a in s.articles:
        full = svc.store.stories.get_article(a.article_id)
        arts.append(a.model_dump(mode="json") | ({"url": full.url, "summary": full.summary, "text": (full.text or "")[:1500],
                                                  "facts": [f.model_dump() for f in full.facts], "entities": [e.name for e in full.entities]} if full else {}))
    d["articles"] = arts
    d["scores"] = [{"company_id": r.company_id, "S": r.S, "tier": r.tier, "direction": r.direction} for p in svc.store.list_profiles()
                   if (r := svc.store.get_result(p.company_id, sid))]
    return d


# --------------------------------------------------------------------------- рейтинг

@router.get("/{ds}/ranking/{cid}")
def ranking(ds: str, cid: str):
    svc = _svc(ds)
    if svc.store.get_profile(cid) is None:
        raise HTTPException(404, "профиль не построен")
    stories_ = {s.story_id: s for s in svc.store.stories.list_stories()}
    rs = svc.store.list_results(cid)
    items = []
    for r in sorted(rs, key=lambda x: (-x.rank, -x.S)):
        s = stories_.get(r.story_id)
        items.append({"story_id": r.story_id, "title": s.title if s else r.story_id, "event_type": s.event_type if s else None, "n_outlets": s.n_outlets if s else None,
                      "S": r.S, "S_pre": r.S_pre, "tier": r.tier, "direction": r.direction, "channels": r.channels, "rank": r.rank, "freshness": r.freshness,
                      "llm_called": r.llm.get("called"), "needs_review": r.needs_review, "flags": r.trace.get("flags", []),
                      "top_driver": r.drivers[0]["factor"] if r.drivers else None, "story_updated": s.last_updated.isoformat() if s else None})
    tiers = {t: sum(1 for i in items if i["tier"] == t) for t in ("critical", "shown", "below_floor", "below_pre")}
    return {"company_id": cid, "tiers": tiers, "items": items, "thresholds": svc.res.scoring["thresholds"], "weights": svc.res.scoring["channels"],
            "llm": {"pairs_with_llm": sum(1 for i in items if i["llm_called"]), "pairs": len(items)}}


@router.get("/{ds}/result/{cid}/{sid}")
def result(ds: str, cid: str, sid: str):
    svc = _svc(ds)
    r = svc.store.get_result(cid, sid)
    s = svc.store.stories.get_story(sid)
    if r is None or s is None:
        raise HTTPException(404, "оценка не найдена — запустите расчёт")
    d = r.model_dump(mode="json")
    d["story"] = _story_brief(s, svc.res) | {"facts": [f.model_dump() for f in s.facts[:6]]}
    for dr in d["drivers"]:
        dr["factor_name"] = svc.res.factors.get(dr["factor"], {}).get("name", dr["factor"])
    d["formulas"] = {"scoring": svc.res.scoring["factor_channel"], "thresholds": svc.res.scoring["thresholds"]}
    return d


@router.get("/{ds}/eval")
def eval_(ds: str, k: int = 5):
    h = hub()
    exp = h.expectations(_ds(ds))
    if exp is None:
        raise HTTPException(404, "для этого набора нет эталонной разметки")
    svc = _svc(ds)
    ss = svc.store.stories.list_stories()
    smap = {s.story_id: s.articles[0].article_id.split("-")[0] for s in ss}
    results = {c: svc.store.list_results(c) for c in exp["labels"] if svc.store.get_profile(c)}
    if not results:
        raise HTTPException(409, "нет оценок — запустите конвейер")
    m = evaluate(results, exp["labels"], smap, k)
    keys = sorted({smap[s.story_id] for s in ss})
    title = {smap[s.story_id]: s.title for s in ss}
    sid_of = {v: k for k, v in smap.items()}
    matrix = []
    for key in keys:
        row = {"key": key, "story_id": sid_of.get(key), "title": title.get(key, ""), "cells": {}}
        for c, rs in results.items():
            r = next((x for x in rs if x.story_id == sid_of.get(key)), None)
            row["cells"][c] = {"label": int(exp["labels"][c].get(key, 0)), "S": r.S if r else None, "tier": r.tier if r else None,
                               "direction": r.direction if r else None, "expected_direction": exp.get("expected_direction", {}).get(c, {}).get(key)}
        matrix.append(row)
    dir_ok = [(c["direction"] == c["expected_direction"]) for r in matrix for c in r["cells"].values() if c["expected_direction"] and c["direction"]]
    return {"metrics": m, "matrix": matrix, "companies": list(results), "direction_accuracy": round(sum(dir_ok) / len(dir_ok), 3) if dir_ok else None,
            "direction_n": len(dir_ok), "note": exp.get("note")}


# --------------------------------------------------------------------------- журнал LLM

@router.get("/{ds}/llm")
def llm_journal(ds: str, limit: int = 200):
    h = hub()
    var = h.var(_ds(ds))
    f = var / "llm_calls.jsonl"
    rows = [json.loads(x) for x in f.read_text("utf-8").splitlines() if x.strip()] if f.exists() else []
    agg: dict[str, dict] = {}
    for r in rows:
        a = agg.setdefault(r["task"], {"task": r["task"], "role": r["role"], "calls": 0, "cached": 0, "tokens_in": 0, "tokens_out": 0, "cost_rub": 0.0, "latency_ms": 0})
        a["calls"] += 1
        a["cached"] += int(r["cached"])
        a["tokens_in"] += r["tokens_in"]
        a["tokens_out"] += r["tokens_out"]
        a["cost_rub"] += r["cost_rub"]
        a["latency_ms"] += r["latency_ms"]
    for a in agg.values():
        a["cost_rub"] = round(a["cost_rub"], 4)
    bf = var / "budget.json"
    spent = json.loads(bf.read_text()).get(date.today().isoformat(), 0.0) if bf.exists() else 0.0
    cfg_b = h.service(ds, llm="off").res.scoring["llm"]["daily_budget_rub"]
    return {"by_task": sorted(agg.values(), key=lambda a: -a["cost_rub"]), "total": {"calls": len(rows), "cost_rub": round(sum(r["cost_rub"] for r in rows), 4),
            "tokens": sum(r["tokens_in"] + r["tokens_out"] for r in rows), "cached": sum(r["cached"] for r in rows)},
            "budget": {"spent_today_rub": spent, "daily_rub": cfg_b}, "recent": rows[-limit:][::-1]}


# --------------------------------------------------------------------------- задачи

class JobIn(BaseModel):
    kind: str                       # onboard | ingest | analyze | rate | pipeline | reset
    company_ids: list[str] | None = None
    company: dict | None = None     # {"company_id","name","answers"} — произвольная компания из формы анкеты
    force: bool = False
    llm: str | None = None          # auto | live | replay | off
    scope: str | None = None        # для reset: all | stories | results


@router.post("/{ds}/jobs", status_code=202)
def start_job(ds: str, body: JobIn):
    h = hub()
    _ds(ds)
    if body.llm == "live" and not h.llm_configured():
        raise HTTPException(409, "LLM не настроена (agent/.env)")
    if body.company:
        c = body.company
        if not c.get("company_id") or not isinstance(c.get("answers"), dict):
            raise HTTPException(422, "company: нужны company_id и answers")
        errs = validate_answers(h.service(ds, llm="off").res, c["answers"])
        if errs:
            raise HTTPException(422, "; ".join(errs[:5]))
    try:
        job = h.start(ds, body.kind, body.model_dump(exclude={"kind"}, exclude_none=True))
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from e
    except (ValueError, KeyError) as e:
        raise HTTPException(422, str(e)) from e
    return {"job_id": job.id}


@router.get("/jobs")
def jobs_list():
    h = hub()
    live = {j.id: j.meta() for j in h.jobs.values()}
    for p in sorted((h.root / "_jobs").glob("*/job.json"), reverse=True)[:60] if (h.root / "_jobs").exists() else []:
        m = json.loads(p.read_text("utf-8"))
        live.setdefault(m["job_id"], m)
    return sorted(live.values(), key=lambda m: m["created"], reverse=True)


def _job(job_id: str):
    h = hub()
    j = h.jobs.get(job_id)
    if j:
        return j
    d = h.root / "_jobs" / Path(job_id).name
    if not (d / "job.json").exists():
        raise HTTPException(404, "задача не найдена")
    from .rating_hub import Job
    m = json.loads((d / "job.json").read_text("utf-8"))
    j = Job(m["job_id"], m["dataset"], m["kind"], m["params"], d)
    j.status, j.created, j.finished, j.summary = m["status"], m["created"], m["finished"], m["summary"]
    ev = d / "events.jsonl"
    j.events = [json.loads(x) for x in ev.read_text("utf-8").splitlines() if x.strip()] if ev.exists() else []
    h.jobs[job_id] = j
    return j


@router.get("/jobs/{job_id}")
def job_detail(job_id: str):
    j = _job(job_id)
    return j.meta()


@router.get("/jobs/{job_id}/events")
async def job_events(job_id: str, after: int = 0):
    j = _job(job_id)

    async def gen():
        i = after
        while True:
            while i < len(j.events):
                ev = j.events[i]
                i += 1
                yield f"data: {json.dumps(ev, ensure_ascii=False, default=str)}\n\n"
            if j.status != "running" and i >= len(j.events):
                return
            await asyncio.sleep(0.15)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
