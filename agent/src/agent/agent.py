"""Сборка агента: зависимости, промпт, инструменты, валидатор, запуск и учёт расходов."""
from __future__ import annotations

import asyncio
import contextlib
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pydantic_ai import Agent
from pydantic_ai.messages import ModelMessagesTypeAdapter
from pydantic_ai.models import Model
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.settings import ModelSettings
from pydantic_ai.usage import UsageLimits

from .config import ROOT, Config, Env, load_config, load_scoring
from .cardmeta import make_cards
from .deps import AgentDeps, Counters, Trace
from .finalize import finalize_digest
from .formatting import format_answer, format_digest
from .log import log, log_messages, log_response, run_log
from .repos.api import ApiNewsRepo
from .roles import ROLES, role_prompt
from .repos.mock import MockAlfaKB, MockMacroRepo, MockNewsRepo, MockWebSearch
from .repos.rag import RagAlfaKB
from .schemas import ChatAnswer, Digest
from .scoring import Scorer
from .store import company_repo
from .tools import register_tools
from .validators import register_validators

PROMPTS = ROOT / "prompts"


class BudgetExceeded(RuntimeError):
    pass


def make_model(role: str, env: Env | None = None, model_id: str | None = None) -> Model:
    env = env or Env()
    model_id = model_id or env.model_id(role)
    if not env.llm_api_key or not model_id:
        raise RuntimeError(f"не настроена модель '{role}': задайте LLM_* в .env в корне репозитория (см. .env.example)")
    return OpenAIChatModel(model_id, provider=OpenAIProvider(base_url=env.llm_api_base_url,
                                                                       api_key=env.llm_api_key))


def now_for(cfg: Config) -> datetime:
    n = cfg.news
    return datetime.now(cfg.mock.now.tzinfo) if n.source == "api" and n.api.use_real_now else cfg.mock.now


def make_news(cfg: Config, now: datetime):
    n = cfg.news
    if n.source == "api":
        a = n.api
        return ApiNewsRepo(host=a.host, port=a.port, scheme=a.scheme, now=now, window_days=a.window_days,
                           max_articles=a.max_articles, timeout_sec=a.timeout_sec)
    return MockNewsRepo(cfg.data_dir)


def make_alfa(cfg: Config, data_dir: Path):
    a = cfg.alfa_kb
    if a.source in ("rag", "rag_bm25"):
        return RagAlfaKB(a.rag.root, use_llm=a.source == "rag", rerank=a.rag.rerank)
    return MockAlfaKB(data_dir, a.source)


def make_deps(cfg: Config, company_id: str, role: str | None = None, question: str | None = None,
              view: str | None = None, run_dir: Path | None = None, mode: str = "full") -> AgentDeps:
    d = cfg.data_dir
    now = now_for(cfg)
    snap = cfg.macro.snapshot == "mock" or (cfg.macro.snapshot == "auto" and cfg.news.source == "mock")
    news, companies = make_news(cfg, now), company_repo(cfg)
    macro = MockMacroRepo(d, cfg.macro.elasticities, snap)
    scorer = Scorer(load_scoring(cfg), news, companies, macro, now, cfg.digest.window_days)
    if companies.get(company_id) is None:
        raise ValueError(f"неизвестная компания {company_id}; доступны: {', '.join(companies.ids())}")
    if view and view != cfg.company.view:
        if not cfg.company.allow_view_override:
            raise ValueError("config: company.allow_view_override=false")
        cfg = cfg.model_copy(update={"company": cfg.company.model_copy(update={"view": view})})
    who = next((u for u in companies.users(company_id) if u.role == role), None) if role else None
    return AgentDeps(news=news, web=MockWebSearch(d), companies=companies, alfa=make_alfa(cfg, d),
                     macro=macro, scorer=scorer, cfg=cfg, now=now, trace=Trace(run_dir), counters=Counters(),
                     company_id=company_id, user_role=role, company_view=cfg.company.view, question=question, mode=mode,
                     role_preset=who.preset if who else role, role_text=f"{who.name} — {who.description}" if who else (role or ""))


def render_prompt(deps: AgentDeps, chat: bool = False) -> str:
    c = deps.cfg
    vals = {
        "{now}": deps.now.isoformat(timespec="minutes"), "{company_id}": deps.company_id,
        "{user_role}": ROLES[deps.user_role]["title"] if deps.user_role in ROLES else "не указана", "{company_view}": deps.company_view,
        "{window_days}": str(c.digest.window_days), "{max_items}": str(c.digest.max_items),
        "{searches_left}": str(c.limits.max_web_searches - deps.counters.web_searches),
        "{fetches_left}": str(c.limits.max_web_fetches - deps.counters.web_fetches),
        "{question_block}": f"Вопрос пользователя: {deps.question}" if deps.question else "",
        "{role_block}": "" if deps.mode == "quick" else f"## Роль пользователя\n{role_prompt(deps.user_role)}",
    }
    text = (PROMPTS / "system.md").read_text(encoding="utf-8")
    if chat:
        text += (PROMPTS / "chat.md").read_text(encoding="utf-8")
    elif deps.mode == "quick":
        text += (PROMPTS / "quick.md").read_text(encoding="utf-8")
    elif deps.mode == "deep":
        text += (PROMPTS / "deep.md").read_text(encoding="utf-8")
    for k, v in vals.items():
        text = text.replace(k, v)
    return text


def build_agent(cfg: Config, model: Model | str | None = None, chat: bool = False, env: Env | None = None) -> Agent:
    out = ChatAnswer if chat else Digest
    ms = cfg.model_settings
    settings = ModelSettings(**{k: v for k, v in (("max_tokens", ms.max_tokens), ("temperature", ms.temperature))
                                if v is not None})
    agent = Agent(model or make_model(cfg.models.agent, env, cfg.models.agent_id), deps_type=AgentDeps, output_type=out,
                  model_settings=settings, retries={"tools": 2, "output": cfg.limits.max_output_retries})
    agent.instructions(lambda ctx: render_prompt(ctx.deps, chat))
    register_tools(agent)
    register_validators(agent, "chat" if chat else "digest")
    return agent


# --------------------------------------------------------------------------- учёт расходов

def _usage_dict(cfg: Config, usage) -> dict:
    rub = (usage.input_tokens * cfg.pricing.rub_per_1m_input + usage.output_tokens * cfg.pricing.rub_per_1m_output) / 1e6
    return {"requests": usage.requests, "tool_calls": usage.tool_calls, "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens, "cost_rub_estimate": round(rub, 4)}


def _daily_path(cfg: Config) -> Path:
    return cfg.runs_dir / "_daily_usage.json"


def spent_today(cfg: Config) -> float:
    p = _daily_path(cfg)
    if not p.exists():
        return 0.0
    return json.loads(p.read_text()).get(datetime.now().date().isoformat(), 0.0)


def _add_spent(cfg: Config, rub: float) -> None:
    p = _daily_path(cfg)
    data = json.loads(p.read_text()) if p.exists() else {}
    k = datetime.now().date().isoformat()
    data[k] = round(data.get(k, 0.0) + rub, 4)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data))


@dataclass
class RunResult:
    run_id: str
    digest: Digest
    deps: AgentDeps
    usage: dict
    messages: list


def limits(cfg: Config) -> UsageLimits:
    return UsageLimits(request_limit=cfg.limits.max_requests, tool_calls_limit=cfg.limits.max_tool_calls)


def _check_budget(cfg: Config, model_is_real: bool) -> None:
    if model_is_real and spent_today(cfg) >= cfg.limits.daily_budget_rub:
        log.error("дневной бюджет исчерпан")
        raise BudgetExceeded(f"дневной бюджет {cfg.limits.daily_budget_rub} ₽ исчерпан")


def _execute(agent: Agent, prompt: str, deps: AgentDeps, cfg: Config, history: list | None = None):
    """Прогон по шагам (agent.iter): после каждого ответа модели в журнал уходят её рассуждения и текст."""
    async def go():
        step = 0
        async with agent.iter(prompt, deps=deps, message_history=history, usage_limits=limits(cfg)) as run:
            async for node in run:
                if Agent.is_model_request_node(node):
                    step += 1
                    log.info("шаг %d: модель думает", step, extra={"kind": "step", "data": {"step": step}})
                elif Agent.is_call_tools_node(node):
                    log_response(node.model_response, step)
                    for p in node.model_response.parts:
                        if type(p).__name__ == "ToolCallPart" and p.tool_name.startswith("final_result"):
                            deps.counters.last_raw = p.args_as_json_str()
            return run.result
    return asyncio.run(go())


def save_partial(deps: AgentDeps, e: Exception) -> dict:
    """Промежуточный результат при ошибке: черновик ответа модели, что он не прошёл, какие источники успел найти и прочитать."""
    c = deps.counters
    read = {r.get("args", {}).get("ref") for r in deps.trace.records if r["tool"] in ("get_article", "fetch_article")}
    sources = []
    for ref in sorted(deps.trace.seen):
        if ref.startswith(("article:", "web:")) and "#" not in ref:
            a = deps.article_by_ref(ref)
            if a:
                sources.append({"ref": ref, "title": a.title, "source": a.source, "published_at": a.published_at.isoformat(),
                                "read": ref in read})
    sources.sort(key=lambda x: (not x["read"], x["ref"]))
    part = {"error": f"{type(e).__name__}: {e}", "draft": c.last_draft.model_dump(mode="json") if c.last_draft else None,
            "draft_errors": c.last_errors, "raw_output": (c.last_raw or "")[:30000] or None, "sources": sources,
            "usage": {"tool_calls": len(deps.trace.records), "output_retries": c.output_retries}}
    if deps.trace.dir:
        (deps.trace.dir / "partial.json").write_text(json.dumps(part, ensure_ascii=False, indent=2), encoding="utf-8")
    return part


@dataclass
class _DraftUsage:
    requests: int = 0
    tool_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0


class _DraftResult:
    """Результат глубокого прогона, закончившегося ошибкой проверки, но с готовым черновиком: ведёт себя как результат агента."""

    def __init__(self, draft: Digest):
        self.output, self.usage = draft, _DraftUsage()

    def all_messages(self) -> list:
        return []


def run_digest(cfg: Config, company_id: str, role: str | None = None, question: str | None = None,
               view: str | None = None, model: Model | str | None = None, run_id: str | None = None,
               persist: bool = True, mode: str = "full") -> RunResult:
    _check_budget(cfg, model is None)
    run_id = run_id or f"{datetime.now():%Y%m%d_%H%M%S}_{company_id}"
    run_dir = cfg.runs_dir / run_id if persist else None
    with run_log(run_dir):
        deps = make_deps(cfg, company_id, role, question, view, run_dir, mode)
        agent = build_agent(cfg, model)
        prompt = question or f"Подготовь дайджест важных событий для компании {company_id} за {cfg.digest.window_days} дней."
        log.info("прогон %s: company=%s role=%s view=%s model=%s вопрос=%r", run_id, company_id, role,
                 deps.company_view, getattr(agent.model, "model_name", model or cfg.models.agent), question)
        try:
            res = _execute(agent, prompt, deps, cfg)
        except Exception as e:
            log.error("прогон %s завершился ошибкой: %s: %s", run_id, type(e).__name__, e)
            part = save_partial(deps, e)
            log.info("сохранён промежуточный результат: %d источников, черновик: %s", len(part["sources"]),
                     "есть" if part["draft"] else "нет", extra={"kind": "partial", "data": {"has_draft": bool(part["draft"])}})
            draft = deps.counters.last_draft
            if mode != "deep" or not isinstance(draft, Digest) or not draft.items:
                raise
            # глубокий анализ должен завершаться: если шаги или повторы кончились, а черновик уже есть — отдаём его с оговоркой
            log.warning("глубокий анализ: ответ не прошёл проверку полностью (%s) — принимаем последний черновик", type(e).__name__)
            draft.data_gaps = [*draft.data_gaps, "часть утверждений не прошла автоматическую проверку полностью — перепроверьте важное по источникам"]
            res = _DraftResult(draft)
        log_messages(res.all_messages())
        digest = finalize_digest(deps, res.output)
        card_cost = 0.0
        # карточки главного экрана: дешёвая модель, одним вызовом на весь дайджест
        helper = None
        if model is None:
            with contextlib.suppress(RuntimeError):
                helper = make_model(cfg.models.helper)
        cards, card_usage = make_cards(digest.items, helper)
        for it, c in zip(digest.items, cards):
            it.card = c
        if card_usage:
            card_cost = _usage_dict(cfg, card_usage)["cost_rub_estimate"]
        for it in digest.items:
            log.info("пункт: %s [importance %.2f] %s", it.title, it.importance, ", ".join(it.sources))
        for s_ in digest.considered_but_skipped:
            log.info("отброшено: %s — %s", s_.source, s_.reason)
        usage = _usage_dict(cfg, res.usage) | {"output_retries": deps.counters.output_retries,
                                                 "web_searches": deps.counters.web_searches,
                                                 "web_fetches": deps.counters.web_fetches}
        log.info("прогон %s готов: %s", run_id, usage)
        if run_dir:
            (run_dir / "digest.json").write_text(digest.model_dump_json(indent=2), encoding="utf-8")
            (run_dir / "digest.md").write_text(format_digest(digest), encoding="utf-8")
            (run_dir / "messages.json").write_bytes(ModelMessagesTypeAdapter.dump_json(res.all_messages()))
            rj = run_dir / "run.json"
            prev_meta = json.loads(rj.read_text(encoding="utf-8")) if rj.exists() else {}   # дашборд уже записал settings
            rj.write_text(json.dumps(
                {"run_id": run_id, "company_id": company_id, "role": role, "question": question,
                 "view": deps.company_view, "stub": model is not None, "mode": mode, "created_at": datetime.now().isoformat(timespec="seconds"),
                 **prev_meta}, ensure_ascii=False, indent=2), encoding="utf-8")
            (run_dir / "usage.json").write_text(json.dumps(usage, ensure_ascii=False, indent=2), encoding="utf-8")
    if model is None:
        _add_spent(cfg, usage["cost_rub_estimate"] + card_cost)
    return RunResult(run_id, digest, deps, usage, res.all_messages())


def ask_followup(cfg: Config, prev: RunResult, question: str, model: Model | str | None = None,
                 record: dict | None = None) -> ChatAnswer:
    """Уточняющий вопрос после дайджеста: история сообщений и трасса прогона сохраняются."""
    _check_budget(cfg, model is None)
    prev.deps.question = question
    agent = build_agent(cfg, model, chat=True)
    with run_log(prev.deps.trace.dir):
        log.info("уточняющий вопрос: %r", question)
        try:
            res = _execute(agent, question, prev.deps, cfg, prev.messages)
        except Exception as e:
            log.error("уточняющий вопрос завершился ошибкой: %s: %s", type(e).__name__, e)
            raise
        log_messages(res.new_messages())
        log.info("ответ на уточнение: %d claims, usage %s", len(res.output.claims), _usage_dict(cfg, res.usage))
        if prev.deps.trace.dir:
            d = prev.deps.trace.dir
            with (d / "chat.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": datetime.now().isoformat(timespec="seconds"), "question": question,
                                    "answer": res.output.model_dump(mode="json"), **(record or {})}, ensure_ascii=False) + "\n")
            (d / "chat.md").open("a", encoding="utf-8").write(f"## {(record or {}).get('question', question)}\n\n{format_answer(res.output)}\n\n")
            (d / "messages.json").write_bytes(ModelMessagesTypeAdapter.dump_json(res.all_messages()))
    prev.messages = res.all_messages()
    if model is None:
        _add_spent(cfg, _usage_dict(cfg, res.usage)["cost_rub_estimate"])
    return res.output


__all__ = ["run_digest", "ask_followup", "build_agent", "make_deps", "load_config"]
