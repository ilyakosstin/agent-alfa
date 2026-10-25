"""HTTP-API дашборда: данные, создание компаний, запуск агента с живой лентой действий, уточняющие вопросы.

Запуск: python -m agent.server [--port 8080]; фронтенд на $mol (собранный alfa_web/-) отдаёт сам.
"""
from __future__ import annotations

import asyncio
import contextlib
import contextvars
import json
import logging
import threading
from datetime import datetime
from pathlib import Path

import yaml
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from pydantic_ai.messages import ModelMessagesTypeAdapter

from .agent import RunResult, _usage_dict, ask_followup, make_alfa, make_deps, make_news, now_for, run_digest
from .config import ROOT, Config, Env, load_config
from .formatting import format_digest
from .log import log
from .repos.api import news_api_up
from .repos.rag import rag_available
from .schemas import Digest
from .store import ROLE_PRESETS, get_store
from .stub import stub_model

cfg = load_config()
app = FastAPI(title="Alfa news agent")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["*"])  # фронт на $mol с дев-сервера MAM (:9080)
from . import rating_api  # noqa: E402  (рейтинг сюжетов под бизнес: /api/rating/...)

from . import accounts_api  # noqa: E402  (компании, роли, регистрация и вход: /api/companies, /api/register, /api/auth)

rating_api.init(cfg)
accounts_api.init(cfg)
app.include_router(accounts_api.router)
app.include_router(rating_api.router)
RUN_ID: contextvars.ContextVar[str | None] = contextvars.ContextVar("run_id", default=None)
ROLES = list(ROLE_PRESETS)   # пресеты ролей; роли компании — в базе (store.py)
VIEWS = ["facts", "narrative", "tags", "raw"]


# --------------------------------------------------------------------------- состояние прогонов и живая лента

class RunState:
    def __init__(self, run_id: str, run_dir: Path, run_cfg: Config | None = None):
        self.run_id, self.dir = run_id, run_dir
        self.cfg = run_cfg or cfg
        self.events: list[dict] = []
        self.status = "idle"          # idle | running | done | error
        self.result: RunResult | None = None
        self.lock = threading.Lock()
        self.busy = False

    def emit(self, ev: dict) -> None:
        with self.lock:
            ev = {"i": len(self.events), "ts": datetime.now().isoformat(timespec="seconds"), **ev}
            self.events.append(ev)
            with (self.dir / "events.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(ev, ensure_ascii=False, default=str) + "\n")


STATES: dict[str, RunState] = {}


class _EventHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        rid = RUN_ID.get()
        st = STATES.get(rid) if rid else None
        if st is None or record.levelno < logging.INFO:
            return
        st.emit({"kind": getattr(record, "kind", "log"), "level": record.levelname.lower(),
                 "msg": record.getMessage(), "data": getattr(record, "data", None)})


_h = _EventHandler()
log.setLevel(logging.DEBUG)
log.addHandler(_h)


def _state(run_id: str) -> RunState:
    if run_id in STATES:
        return STATES[run_id]
    d = cfg.runs_dir / run_id
    if not (d / "digest.json").exists() and not (d / "run.json").exists():
        raise HTTPException(404, "прогон не найден")
    st = RunState(run_id, d)
    if (d / "run.json").exists():
        st.cfg = _apply_settings(json.loads((d / "run.json").read_text(encoding="utf-8")).get("settings") or {})
    ev = d / "events.jsonl"
    if ev.exists():
        st.events = [json.loads(x) for x in ev.read_text(encoding="utf-8").splitlines() if x.strip()]
    st.status = "done" if (d / "digest.json").exists() else "error"
    STATES[run_id] = st
    return st


def _restore(st: RunState) -> RunResult:
    """Прогон из файлов: история сообщений и трасса нужны для уточняющих вопросов после перезапуска сервера."""
    if st.result:
        return st.result
    meta = json.loads((st.dir / "run.json").read_text(encoding="utf-8")) if (st.dir / "run.json").exists() else None
    if not meta or not (st.dir / "messages.json").exists():
        raise HTTPException(409, "для этого прогона нет сохранённой истории сообщений — уточнения недоступны")
    deps = make_deps(st.cfg, meta["company_id"], meta["role"], meta["question"], meta["view"], st.dir)
    tr = st.dir / "trace.jsonl"
    for line in tr.read_text(encoding="utf-8").splitlines() if tr.exists() else []:
        rec = json.loads(line)
        deps.trace.seen |= set(rec.get("result_ids", []))
        deps.trace.records.append(rec)
    digest = Digest.model_validate_json((st.dir / "digest.json").read_text(encoding="utf-8"))
    msgs = ModelMessagesTypeAdapter.validate_json((st.dir / "messages.json").read_bytes())
    st.result = RunResult(st.run_id, digest, deps, json.loads((st.dir / "usage.json").read_text(encoding="utf-8")), msgs)
    return st.result


def _apply_settings(st: dict) -> Config:
    """Настройки прогона из формы → копия конфига: лимит токенов, источник базы Альфы, id модели."""
    c = cfg
    if st.get("max_tokens") is not None:
        c = c.model_copy(update={"model_settings": c.model_settings.model_copy(update={"max_tokens": st["max_tokens"] or None})})
    if st.get("news_source"):
        c = c.model_copy(update={"news": c.news.model_copy(update={"source": st["news_source"]})})
    lim = {k: st[k] for k in ("max_tool_calls", "max_requests") if st.get(k)}
    if lim:
        c = c.model_copy(update={"limits": c.limits.model_copy(update=lim)})
    if st.get("alfa_source"):
        c = c.model_copy(update={"alfa_kb": c.alfa_kb.model_copy(update={"source": st["alfa_source"]})})
    if st.get("model_id"):
        c = c.model_copy(update={"models": c.models.model_copy(update={"agent_id": st["model_id"]})})
    return c


def _hint(e: Exception) -> str:
    m = f"{type(e).__name__}: {e}"
    if "UsageLimitExceeded" in m or "tool_calls_limit" in m or "request_limit" in m:
        m += "\n→ Достигнут лимит шагов агента: увеличьте «Макс. вызовов инструментов» / «Макс. запросов к модели» в настройках запуска."
    if "IncompleteToolCall" in m or "token limit" in m:
        m += "\n→ Ответ модели не поместился в лимит токенов: увеличьте «Лимит токенов ответа» в настройках запуска."
    return m


def _model_for(stub: bool, company_id: str, chat: bool = False):
    return stub_model(company_id, chat=chat) if stub else None


def _spawn(st: RunState, fn) -> None:
    ctx = contextvars.copy_context()
    threading.Thread(target=lambda: ctx.run(fn), daemon=True).start()


# --------------------------------------------------------------------------- мета и данные

def _llm_configured() -> bool:
    e = Env()
    return bool(e.llm_api_key and e.llm_api_key != "changeme" and e.llm_strong_model and e.llm_api_base_url)


def _taxonomy() -> dict:
    p = ROOT.parent / "news_parser" / "config" / "taxonomy.yaml"
    out: dict = {"macro_factors": [], "okved_sections": []}
    if p.exists():
        t = yaml.safe_load(p.read_text(encoding="utf-8"))
        out = {k: t.get(k, {}).get("values", []) for k in out}
    return out


@app.get("/api/meta")
def meta():
    return {"roles": ROLES, "views": VIEWS, "default_view": cfg.company.view, "llm_configured": _llm_configured(),
            "now": cfg.mock.now.isoformat(), "limits": cfg.limits.model_dump(), "taxonomy": _taxonomy(),
            "settings": {"max_tokens": cfg.model_settings.max_tokens, "max_tool_calls": cfg.limits.max_tool_calls,
                         "max_requests": cfg.limits.max_requests, "alfa_source": cfg.alfa_kb.source,
                         "model_id": cfg.models.agent_id or Env().llm_strong_model},
            "real_alfa_available": (ROOT.parent / "parsing_baseline").exists(),
            "rag_available": rag_available(cfg.alfa_kb.rag.root),
            "news": {"default": cfg.news.source, "host": cfg.news.api.host, "port": cfg.news.api.port,
                     "up": news_api_up(cfg.news.api.host, cfg.news.api.port, cfg.news.api.scheme)}}


@app.get("/api/companies/{cid}/tags")
def company_tag_profile(cid: str):
    """Теги компании по новой системе (SPEC_tags.md): берётся профиль из первого набора рейтинга, где он построен."""
    from .rating_api import company_tags
    from .rating_hub import DATASETS
    for d in DATASETS:
        if (rating_api.hub().var(d.id) / "profiles" / f"{cid}.json").exists():
            return company_tags(d.id, cid)
    raise HTTPException(404, "профиль рейтинга для компании не построен — запустите онбординг в разделе «Рейтинг сюжетов»")


def _jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []


def _read(p: Path):
    if not p.exists():
        raise HTTPException(404, "не найдено")
    return json.loads(p.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- клиентский экран (Альфа-Бизнес)

@app.get("/api/client/{cid}/latest")
def client_latest(cid: str, role: str | None = None):
    """Последний успешный дайджест компании (сначала — для этой роли). Клиентский экран показывает его без ожидания."""
    if not cfg.runs_dir.exists():
        raise HTTPException(404, "дайджестов ещё нет")
    best = None
    for d in sorted(cfg.runs_dir.iterdir(), reverse=True):
        if not d.is_dir() or d.name.startswith("eval_") or not (d / "digest.json").exists():
            continue
        run = json.loads((d / "run.json").read_text(encoding="utf-8")) if (d / "run.json").exists() else {}
        if (run.get("company_id") or d.name.split("_", 2)[-1]) != cid or run.get("question"):
            continue
        if role is None or run.get("role") == role:
            best = (d, run)
            break
        best = best or (d, run)
    if best is None:
        raise HTTPException(404, "дайджестов для компании ещё нет — запустите анализ")
    d, run = best
    return {"run_id": d.name, "role": run.get("role"), "stub": run.get("stub"),
            "news_source": (run.get("settings") or {}).get("news_source") or cfg.news.source,
            "digest": json.loads((d / "digest.json").read_text(encoding="utf-8")),
            "chat": _jsonl(d / "chat.jsonl")}


def _level(x: float) -> str:
    return "high" if x >= 0.7 else "mid" if x >= 0.5 else "low"


@app.get("/api/client/{cid}/feed")
def client_feed(cid: str, role: str | None = None):
    """Лента экрана клиента: сюжеты, уже разобранные фоновой обработкой (быстрый или глубокий анализ), — без ожидания агента.

    Пока фоновая обработка ничего не разобрала, отдаются пункты последнего дайджеста (ручной прогон агента)."""
    from .pipeline_api import pl

    items: list[dict] = []
    for r in pl().items(company=cid, limit=100):
        full = pl().item(r["id"]) or {}
        ins = full.get("deep") or full.get("quick")
        if not ins:
            continue
        run = (r["deep_run_id"] if full.get("deep") else None) or r["quick_run_id"]
        items.append({"key": f"p{r['id']}", "item_id": r["id"], "title": ins.get("title") or r["title"], "importance": round(r["S"], 3),
                      "level": _level(r["S"]), "direction": r["direction"], "status": r["status"], "deep": bool(full.get("deep")),
                      "missing": [] if full.get("deep") else r["missing_titles"], "insight": ins, "run_id": run,
                      "updated": r["story_updated"] or r["updated"], "notified": r["notified"]})
    source = "pipeline"
    latest = None
    if not items:
        try:
            latest = client_latest(cid, role)
        except HTTPException:
            latest = None
        source = "digest" if latest else "empty"
        for i, it in enumerate((latest or {}).get("digest", {}).get("items", [])):
            items.append({"key": f"d{i}", "item_id": None, "title": it["title"], "importance": it["importance"], "level": _level(it["importance"]),
                          "direction": None, "status": "digest", "deep": True, "missing": [], "insight": it, "run_id": latest["run_id"],
                          "updated": latest["digest"].get("generated_at"), "notified": False})
    items.sort(key=lambda x: -x["importance"])
    runs = {x["run_id"] for x in items if x["run_id"]}
    chat = [c | {"run_id": rid} for rid in runs for c in _jsonl(cfg.runs_dir / rid / "chat.jsonl") if (c.get("fragment") or "").startswith("client:")]
    notes = pl().notifications(cid, unread_only=True, limit=20)
    st = pl().status()
    return {"source": source, "items": items, "chat": chat, "notifications": notes,
            "news_source": (latest or {}).get("news_source") or cfg.news.source,
            "pipeline": {"enabled": st.get("enabled"), "state": st.get("state"), "last_cycle": st.get("last_cycle")}}


@app.get("/api/client/sources")
def client_sources(refs: str, src: str = "mock"):
    """Заголовок, издание, дата и URL первоисточника для ссылок article:/web: (для перехода к первоисточнику)."""
    c = cfg.model_copy(update={"news": cfg.news.model_copy(update={"source": src if src in ("mock", "api") else "mock"})})
    out = []
    try:
        news = make_news(c, now_for(c))
    except Exception:  # noqa: BLE001 — news_parser недоступен: отдаём то, что есть
        news = None
    web = {x["slug"]: x for x in _jsonl(cfg.data_dir / "web/index.jsonl")}
    for ref in [r for r in refs.split(",") if r][:30]:
        base = ref.split("#")[0]
        kind, _, rid = base.partition(":")
        item = {"ref": ref}
        if kind == "article" and news is not None:
            a = news.get(rid)
            if a:
                item |= {"title": a.title, "source": a.source, "source_type": a.source_type, "url": a.url,
                         "published_at": a.published_at.isoformat()}
        elif kind == "web" and rid in web:
            w = web[rid]
            item |= {"title": w["title"], "source": w["domain"], "url": w["url"], "published_at": w["published_at"]}
        out.append(item)
    return out


class FeedbackIn(BaseModel):
    company_id: str
    kind: str                              # useful | not_relevant | wrong_profile | hide | offer_click
    item_title: str
    run_id: str | None = None
    user_role: str | None = None
    sources: list[str] = []
    comment: str | None = None


FEEDBACK_KINDS = {"useful", "not_relevant", "wrong_profile", "hide", "offer_click"}


@app.post("/api/feedback", status_code=201)
def feedback(body: FeedbackIn):
    """Обратная связь пользователя по карточке (критерий 08): пишется в runs/feedback.jsonl."""
    if body.kind not in FEEDBACK_KINDS:
        raise HTTPException(422, f"kind: {' | '.join(sorted(FEEDBACK_KINDS))}")
    cfg.runs_dir.mkdir(parents=True, exist_ok=True)
    rec = body.model_dump() | {"ts": datetime.now().isoformat(timespec="seconds")}
    with (cfg.runs_dir / "feedback.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return {"ok": True}


@app.get("/api/feedback")
def feedback_list(company_id: str | None = None):
    rows = _jsonl(cfg.runs_dir / "feedback.jsonl")
    rows = [r for r in rows if company_id is None or r["company_id"] == company_id]
    summary: dict[str, int] = {}
    for r in rows:
        summary[r["kind"]] = summary.get(r["kind"], 0) + 1
    return {"items": rows, "summary": summary}


@app.get("/api/data/news")
def news_list(src: str = "api"):
    """Лента новостей: по умолчанию настоящие статьи news_parser; src=mock — встроенная мок-лента (скрыта в интерфейсе)."""
    if src == "mock":
        return sorted(_jsonl(cfg.data_dir / "news/feed/_index.jsonl"), key=lambda x: x["published_at"], reverse=True)
    c = cfg.model_copy(update={"news": cfg.news.model_copy(update={"source": "api"})})
    try:
        arts = make_news(c, now_for(c)).all()
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"news_parser недоступен: {e}") from e
    return [{"id": a.id, "title": a.title, "summary": a.header.summary if a.header else "", "published_at": a.published_at.isoformat(),
             "source": a.source, "source_type": a.source_type, "trust": a.trust, "url": a.url,
             "event_type": a.header.event_type if a.header else None,
             "business_relevance": a.header.business_relevance if a.header else None}
            for a in sorted(arts, key=lambda x: x.published_at, reverse=True)]


@app.get("/api/data/news/{aid}")
def news_item(aid: str, src: str = "api"):
    if src == "api":                       # статья из news_parser (id там числовые и пересекаются с мок-id)
        c = cfg.model_copy(update={"news": cfg.news.model_copy(update={"source": "api"})})
        try:
            a = make_news(c, now_for(c)).get(aid)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, str(e)) from e
        if a is None:
            raise HTTPException(404, "не найдено")
        return a.model_dump(mode="json")
    return _read(cfg.data_dir / "news/feed" / f"{Path(aid).name}.json")


@app.get("/api/data/web")
def web_list():
    return _jsonl(cfg.data_dir / "web/index.jsonl")


@app.get("/api/data/web/{slug}")
def web_item(slug: str):
    return _read(cfg.data_dir / "web/pages" / f"{Path(slug).name}.json")


@app.get("/api/data/alfa")
def alfa_list():
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((cfg.data_dir / "alfa_kb").glob("*.json"))]


@app.get("/api/kb/docs")
def kb_docs():
    """База знаний Альфы, которой пользуется агент (config alfa_kb.source): список документов."""
    kb = make_alfa(cfg, cfg.data_dir)
    return {"source": cfg.alfa_kb.source,
            "docs": [{"doc_id": d.doc_id, "title": d.title, "date": d.date, "paragraphs": len(d.paragraphs)} for d in kb.all()]}


@app.get("/api/kb/docs/{doc_id}")
def kb_doc(doc_id: str):
    """Документ базы знаний целиком: абзацы с id (ссылки вида alfa:<doc_id>#pNN)."""
    d = make_alfa(cfg, cfg.data_dir).get(doc_id)
    if d is None:
        raise HTTPException(404, "документ не найден")
    return d.model_dump(mode="json")


@app.get("/api/data/macro")
def macro():
    return {"snapshot": _read(cfg.data_dir / "macro/snapshot.json"),
            "elasticities_csv": (cfg.data_dir / "macro/elasticities.csv").read_text(encoding="utf-8")}


@app.get("/api/data/eval")
def eval_data():
    return {f: (cfg.data_dir / "eval" / f).read_text(encoding="utf-8") for f in ("scenarios.yaml", "labels.yaml")
            if (cfg.data_dir / "eval" / f).exists()}


# --------------------------------------------------------------------------- прогоны

class RunIn(BaseModel):
    company_id: str
    role: str | None = None
    question: str | None = None
    view: str | None = None
    stub: bool = False                    # True — AI-выводы заглушкой (mock), False — настоящая LLM
    max_tokens: int | None = None         # лимит токенов одного ответа модели; 0 — без явного лимита
    max_tool_calls: int | None = None     # лимит вызовов инструментов за прогон
    max_requests: int | None = None       # лимит запросов к модели за прогон
    news_source: str | None = None        # mock | api (сервис news_parser)
    alfa_source: str | None = None        # mock | real | both
    model_id: str | None = None


class AskIn(BaseModel):
    question: str
    stub: bool = False
    max_tokens: int | None = None
    fragment: str | None = None           # ключ фрагмента дайджеста, под которым задан вопрос ("<пункт>:<раздел>")
    context: str | None = None            # текст этого фрагмента — передаётся агенту вместе с вопросом


@app.post("/api/runs", status_code=202)
def start_run(body: RunIn):
    if body.view and body.view not in VIEWS:
        raise HTTPException(422, "неизвестный режим профиля")
    if not body.stub and not _llm_configured():
        raise HTTPException(409, "LLM не настроена (agent/.env) — включите режим заглушки")
    if get_store(cfg).get(body.company_id) is None:
        raise HTTPException(404, "компания не найдена")
    if body.role and body.role not in {r["key"] for r in get_store(cfg).roles(body.company_id)}:
        raise HTTPException(422, "у компании нет такой роли")
    if body.alfa_source and body.alfa_source not in ("mock", "real", "both", "rag", "rag_bm25"):
        raise HTTPException(422, "alfa_source: mock | real | both | rag | rag_bm25")
    if body.news_source and body.news_source not in ("mock", "api"):
        raise HTTPException(422, "news_source: mock | api")
    if body.news_source == "api":
        a = cfg.news.api
        if not news_api_up(a.host, a.port, a.scheme):
            raise HTTPException(409, f"news_parser недоступен по {a.scheme}://{a.host}:{a.port} — запустите сервис или поправьте news.api в config.yaml")
    settings = {"max_tokens": body.max_tokens, "max_tool_calls": body.max_tool_calls, "max_requests": body.max_requests, "news_source": body.news_source, "alfa_source": body.alfa_source, "model_id": (body.model_id or "").strip() or None}
    run_cfg = _apply_settings(settings)
    run_id = f"{datetime.now():%Y%m%d_%H%M%S}_{body.company_id}"
    d = run_cfg.runs_dir / run_id
    d.mkdir(parents=True, exist_ok=True)
    st = RunState(run_id, d, run_cfg)
    st.status, st.busy = "running", True
    STATES[run_id] = st
    RUN_ID.set(run_id)

    def work():
        try:
            st.result = run_digest(run_cfg, body.company_id, body.role, (body.question or "").strip() or None, body.view,
                                   model=_model_for(body.stub, body.company_id), run_id=run_id)
            st.status = "done"
        except Exception as e:  # noqa: BLE001
            st.status = "error"
            st.emit({"kind": "error", "level": "error", "msg": _hint(e)})
        finally:
            st.busy = False
            st.emit({"kind": "status", "level": "info", "msg": st.status, "data": {"status": st.status}})

    (d / "run.json").write_text(json.dumps(
        {"run_id": run_id, "company_id": body.company_id, "role": body.role, "question": body.question,
         "view": body.view or cfg.company.view, "stub": body.stub, "settings": settings,
         "created_at": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False, indent=2), encoding="utf-8")
    _spawn(st, work)
    return {"run_id": run_id}


def _new_run(company_id: str, role: str | None, question: str | None, view: str | None, stub: bool, run_cfg: Config, meta: dict | None) -> RunState:
    """Каталог прогона, run.json и состояние для живой ленты (общее для запуска из панели и из фонового конвейера)."""
    base = f"{datetime.now():%Y%m%d_%H%M%S}_{company_id}"
    run_id, n = base, 1
    while (run_cfg.runs_dir / run_id).exists() or run_id in STATES:
        n += 1
        run_id = f"{base}_{n}"
    d = run_cfg.runs_dir / run_id
    d.mkdir(parents=True, exist_ok=True)
    st = RunState(run_id, d, run_cfg)
    st.status, st.busy = "running", True
    STATES[run_id] = st
    settings = {"max_tool_calls": run_cfg.limits.max_tool_calls, "max_requests": run_cfg.limits.max_requests, "news_source": run_cfg.news.source,
                "alfa_source": run_cfg.alfa_kb.source, "max_tokens": run_cfg.model_settings.max_tokens}
    (d / "run.json").write_text(json.dumps(
        {"run_id": run_id, "company_id": company_id, "role": role, "question": question, "view": view or cfg.company.view, "stub": stub,
         "settings": settings, "created_at": datetime.now().isoformat(timespec="seconds"), **(meta or {})}, ensure_ascii=False, indent=2), encoding="utf-8")
    return st


def _finish(st: RunState) -> None:
    st.busy = False
    st.emit({"kind": "status", "level": "info", "msg": st.status, "data": {"status": st.status}})


def run_agent_sync(company_id: str, role: str | None, question: str, stub: bool, cfg: Config, mode: str = "quick", meta: dict | None = None,
                   candidates: list[dict] | None = None) -> dict:
    """Синхронный прогон агента для фонового конвейера; ход виден в «Прогонах» панели так же, как у ручного запуска."""
    st = _new_run(company_id, role, question, None, stub, cfg, meta)
    token = RUN_ID.set(st.run_id)
    try:
        model = stub_model(company_id, candidates=candidates) if stub else None
        st.result = run_digest(cfg, company_id, role, question, None, model=model, run_id=st.run_id, mode=mode)
        st.status = "done"
        return {"run_id": st.run_id, "digest": st.result.digest, "usage": st.result.usage}
    except Exception as e:  # noqa: BLE001
        st.status = "error"
        st.emit({"kind": "error", "level": "error", "msg": _hint(e)})
        e.run_id = st.run_id  # type: ignore[attr-defined]
        raise
    finally:
        RUN_ID.reset(token)
        _finish(st)


def start_run_async(company_id: str, question: str, stub: bool, cfg: Config, meta: dict | None = None, role: str | None = None) -> str:
    """Фоновый полный прогон (глубокий анализ по кнопке): возвращает run_id сразу."""
    st = _new_run(company_id, role, question, None, stub, cfg, meta)

    def work():
        RUN_ID.set(st.run_id)
        try:
            st.result = run_digest(cfg, company_id, role, question, None, model=_model_for(stub, company_id), run_id=st.run_id)
            st.status = "done"
        except Exception as e:  # noqa: BLE001
            st.status = "error"
            st.emit({"kind": "error", "level": "error", "msg": _hint(e)})
        finally:
            _finish(st)

    _spawn(st, work)
    return st.run_id


@app.get("/api/runs")
def runs():
    out = []
    for d in sorted(cfg.runs_dir.iterdir(), reverse=True) if cfg.runs_dir.exists() else []:
        if not d.is_dir() or d.name.startswith("eval_") or not (d / "run.json").exists() and not (d / "digest.json").exists():
            continue
        m = json.loads((d / "run.json").read_text(encoding="utf-8")) if (d / "run.json").exists() else {
            "run_id": d.name, "company_id": d.name.split("_", 2)[-1], "role": None, "question": None, "stub": None}
        st = STATES.get(d.name)
        m["status"] = st.status if st else ("done" if (d / "digest.json").exists() else "error")
        out.append(m)
    return out


@app.get("/api/runs/{run_id}")
def run_detail(run_id: str):
    st = _state(run_id)
    d = st.dir
    rd = lambda n: json.loads((d / n).read_text(encoding="utf-8")) if (d / n).exists() else None  # noqa: E731
    return {"run": rd("run.json") or {"run_id": run_id}, "status": st.status, "digest": rd("digest.json"),
            "usage": rd("usage.json"), "chat": _jsonl(d / "chat.jsonl"), "busy": st.busy,
            "partial": rd("partial.json"), "files": sorted(p.name for p in d.iterdir()), "events_total": len(st.events)}


@app.get("/api/runs/{run_id}/file/{name}")
def run_file(run_id: str, name: str):
    p = cfg.runs_dir / run_id / Path(name).name
    if not p.is_file():
        raise HTTPException(404)
    return FileResponse(p, filename=p.name)


@app.get("/api/runs/{run_id}/events")
async def run_events(run_id: str, after: int = 0):
    """SSE: воспроизводит накопленные события и дальше шлёт новые; закрывается после status done/error."""
    st = _state(run_id)

    async def gen():
        i = after
        while True:
            while i < len(st.events):
                ev = st.events[i]
                i += 1
                yield f"data: {json.dumps(ev, ensure_ascii=False, default=str)}\n\n"
                if ev["kind"] == "status":
                    return
            if not st.busy and st.status != "running":
                return
            await asyncio.sleep(0.15)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.post("/api/runs/{run_id}/ask", status_code=202)
def ask(run_id: str, body: AskIn):
    st = _state(run_id)
    if st.busy:
        raise HTTPException(409, "агент ещё работает")
    if not body.question.strip():
        raise HTTPException(422, "пустой вопрос")
    if not body.stub and not _llm_configured():
        raise HTTPException(409, "LLM не настроена (agent/.env) — включите режим заглушки")
    prev = _restore(st)
    if body.max_tokens is not None:
        ms = st.cfg.model_settings.model_copy(update={"max_tokens": body.max_tokens or None})
        st.cfg = st.cfg.model_copy(update={"model_settings": ms})
    st.busy, st.status = True, "running"
    RUN_ID.set(run_id)
    q = body.question.strip()
    full_q = f"Контекст фрагмента дайджеста:\n{body.context.strip()}\n\nВопрос: {q}" if body.context else q
    record = {"question": q, **({"fragment": body.fragment} if body.fragment else {})}
    st.emit({"kind": "question", "level": "info", "msg": q})

    def work():
        try:
            ans = ask_followup(st.cfg, prev, full_q, _model_for(body.stub, prev.deps.company_id, chat=True), record)
            st.status = "done"
            st.emit({"kind": "answer", "level": "info", "msg": ans.text, "data": ans.model_dump(mode="json")})
        except Exception as e:  # noqa: BLE001
            st.status = "done"        # дайджест уже есть; ошибка относится только к этому вопросу
            st.emit({"kind": "error", "level": "error", "msg": _hint(e)})
        finally:
            st.busy = False
            st.emit({"kind": "status", "level": "info", "msg": st.status, "data": {"status": st.status}})

    _spawn(st, work)
    return {"events_from": len(st.events)}


# --------------------------------------------------------------------------- фоновый конвейер (/api/pipeline/...)

from . import pipeline_api  # noqa: E402

PIPELINE = pipeline_api.init(cfg, run_agent_sync, start_run_async)
app.include_router(pipeline_api.router)


@contextlib.asynccontextmanager
async def _lifespan(_app):
    rating_api.warm_tags()           # модели тегов и теги компаний — заранее, чтобы страница компании не ждала
    PIPELINE.start()                 # планировщик: циклы идут, только если pipeline.enabled
    yield
    PIPELINE.stop()


app.router.lifespan_context = _lifespan


# --------------------------------------------------------------------------- статика фронтенда

# Прокси к API news_parser для раздела «Новости парсера» в alfa_web: браузер ходит только на сервер агента (без CORS и открытого порта :8000).
@app.get("/parser/{path:path}")
def parser_proxy(path: str, request: Request):
    import httpx
    from fastapi import Response
    a = cfg.news.api
    try:
        r = httpx.get(f"{a.scheme}://{a.host}:{a.port}/{path}", params=dict(request.query_params), timeout=30)
    except httpx.HTTPError as e:
        raise HTTPException(502, f"news_parser недоступен: {e}") from e
    return Response(r.content, status_code=r.status_code, media_type=r.headers.get("content-type"))


# Фронтенд — один SPA на $mol (MAM): alfa_web/-. В Docker собирается в agent/Dockerfile.server, локально — дев-сервер MAM.
#   /           — экран клиента «Альфа-Бизнес» с новостями для бизнеса; консоль разработчика и дашборд парсера — #!section=...
#   /alfa_web/  — тот же SPA (прежний адрес, ссылки продолжают работать)
# Монтируется после всех /api-маршрутов: «/» перехватывает только то, что API не обработал.
ALFA_WEB = ROOT.parent / "alfa_web" / "-"
if ALFA_WEB.exists():
    app.mount("/alfa_web", StaticFiles(directory=ALFA_WEB, html=True), name="alfa_web")
    app.mount("/", StaticFiles(directory=ALFA_WEB, html=True), name="site")


def main() -> None:
    import argparse

    import uvicorn
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8080)  # 8000 по умолчанию занят news_parser
    a = ap.parse_args()
    uvicorn.run(app, host=a.host, port=a.port)


if __name__ == "__main__":
    main()
