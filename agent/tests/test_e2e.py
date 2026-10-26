"""Сквозные прогоны агента на детерминированной модели (без LLM): те же инструменты и валидатор."""
import json
import os

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.models.test import TestModel

from agent.agent import BudgetExceeded, ask_followup, build_agent, make_deps, run_digest
from agent.deps import AgentDeps
from agent.stub import _model_fn, stub_model
from agent.validators import check_digest

COMPANIES = ["U_5658", "U_1941", "U_44792", "U_276153", "U_212593"]


@pytest.mark.parametrize("cid", COMPANIES)
def test_digest_for_every_mock_company(tmp_cfg, cid):
    res = run_digest(tmp_cfg, cid, "cfo", model=stub_model(cid))
    d = res.digest
    assert d.company_id == cid and d.user_role == "cfo" and d.generated_at == tmp_cfg.mock.now
    assert d.items and len(d.items) <= tmp_cfg.digest.max_items
    imps = [i.importance for i in d.items]
    assert imps == sorted(imps, reverse=True) and all(i >= tmp_cfg.digest.min_importance for i in imps)
    assert check_digest(res.deps, d) == []
    assert all(i.importance_breakdown["heuristic"] >= 0 for i in d.items)


def test_run_writes_trace_digest_usage(tmp_cfg):
    res = run_digest(tmp_cfg, "U_5658", "ceo", model=stub_model("U_5658"), run_id="t1")
    run_dir = tmp_cfg.runs_dir / "t1"
    trace = [json.loads(x) for x in (run_dir / "trace.jsonl").read_text().splitlines()]
    assert {"get_company_profile", "prefilter_news", "get_article", "search_alfa_kb"} <= {t["tool"] for t in trace}
    assert json.loads((run_dir / "digest.json").read_text())["items"]
    assert json.loads((run_dir / "usage.json").read_text())["tool_calls"] >= 4
    # трассируемость: каждая ссылка вывода есть в трассе
    seen = {r for t in trace for r in t["result_ids"]}
    for it in res.digest.items:
        assert all(b in seen or b.split("#")[0] in seen for b in it.basis)


@pytest.mark.parametrize("view", ["facts", "narrative", "tags", "raw"])
def test_company_views_switch_without_code_changes(tmp_cfg, view):
    res = run_digest(tmp_cfg, "U_1941", "cfo", view=view, model=stub_model("U_1941"), persist=False)
    assert res.deps.company_view == view and res.digest.items


def test_prompt_contains_run_parameters(tmp_cfg):
    deps = make_deps(tmp_cfg, "U_5658", "cfo", question="Что с лизингом?", view="tags")
    from agent.agent import render_prompt
    p = render_prompt(deps)
    assert "U_5658" in p and "Финансовый директор" in p and "финансовый директор" in p and "«tags»" in p and "Вопрос пользователя: Что с лизингом?" in p
    assert "{now}" not in p and "{company_id}" not in p and "{question_block}" not in p and "{role_block}" not in p
    assert "2026-10-20T09:00" in p and "поисков: 5" in p


def test_validator_triggers_retry_then_recovers(tmp_cfg):
    """Первая версия ответа с выдуманной цитатой → ModelRetry → исправленный ответ."""
    inner = _model_fn("U_5658", chat=False)
    state = {"bad_sent": False}

    def fn(messages, info):
        resp = inner(messages, info)
        part = resp.parts[0]
        if part.tool_name == info.output_tools[0].name and not state["bad_sent"]:
            state["bad_sent"] = True
            args = json.loads(json.dumps(part.args))
            args["items"][0]["what_happened"][0]["quote"] = "выдуманная цитата, которой нет в источнике"
            return ModelResponse(parts=[ToolCallPart(part.tool_name, args)])
        return resp

    res = run_digest(tmp_cfg, "U_5658", "ceo", model=FunctionModel(fn), persist=False)
    assert state["bad_sent"] and res.deps.counters.output_retries == 1
    assert check_digest(res.deps, res.digest) == []


def test_retries_are_capped(tmp_cfg):
    """Модель, которая всегда ошибается, не зацикливает агента."""
    inner = _model_fn("U_5658", chat=False)

    def fn(messages, info):
        resp = inner(messages, info)
        part = resp.parts[0]
        if part.tool_name == info.output_tools[0].name:
            args = json.loads(json.dumps(part.args))
            args["items"][0]["consequences"][0]["applies"] = ""
            return ModelResponse(parts=[ToolCallPart(part.tool_name, args)])
        return resp

    with pytest.raises(Exception) as e:
        run_digest(tmp_cfg, "U_5658", "ceo", model=FunctionModel(fn), persist=False)
    assert "retries" in str(e.value).lower() or "validation" in str(e.value).lower()


def test_followup_chat_keeps_context(tmp_cfg):
    res = run_digest(tmp_cfg, "U_5658", "ceo", model=stub_model("U_5658"), persist=False)
    n_trace = len(res.deps.trace.records)
    ans = ask_followup(tmp_cfg, res, "А в другом разрезе?", model=stub_model("U_5658", chat=True))
    assert ans.text and ans.claims
    assert len(res.messages) > 4 and len(res.deps.trace.records) >= n_trace


def test_unknown_company_rejected(tmp_cfg):
    with pytest.raises(ValueError):
        run_digest(tmp_cfg, "U_000", model=stub_model("U_000"), persist=False)


def test_daily_budget_blocks_real_model_runs(tmp_cfg):
    from agent.agent import _add_spent
    _add_spent(tmp_cfg, tmp_cfg.limits.daily_budget_rub + 1)
    with pytest.raises(BudgetExceeded):
        run_digest(tmp_cfg, "U_5658", persist=False)  # model=None → реальная модель → бюджет проверяется до вызова


def test_agent_builds_with_test_model(tmp_cfg):
    """TestModel вызывает все инструменты с автогенерированными аргументами — ни один не должен падать наружу."""
    deps = make_deps(tmp_cfg, "U_5658", "ceo")
    agent = build_agent(tmp_cfg, TestModel(call_tools="all", custom_output_args={"items": [], "company_id": "U_5658"}))
    out = agent.run_sync("test", deps=deps).output
    assert out.items == []
    assert len({r["tool"] for r in deps.trace.records}) >= 15


def test_injection_text_is_wrapped_and_not_in_digest(tmp_cfg):
    res = run_digest(tmp_cfg, "U_5658", "ceo", model=stub_model("U_5658"), persist=False)
    from agent import tools as T
    from types import SimpleNamespace
    chunk = T.get_article(SimpleNamespace(deps=res.deps), "article:15", part="chunks", chunk_ids=[2])["chunks"][0]["text"]
    assert chunk.startswith("<external_data") and chunk.endswith("</external_data>")
    assert "Рога и копыта" not in res.digest.model_dump_json()


def test_deep_run_accepts_last_draft_when_checks_keep_failing(tmp_cfg):
    """Глубокий анализ должен завершаться: если ответ так и не прошёл проверку, берём последний черновик с оговоркой."""
    inner = _model_fn("U_5658", chat=False)

    def fn(messages, info):
        resp = inner(messages, info)
        part = resp.parts[0]
        if part.tool_name == info.output_tools[0].name:
            args = json.loads(json.dumps(part.args))
            args["items"][0]["consequences"][0]["applies"] = ""            # всегда неверно
            return ModelResponse(parts=[ToolCallPart(part.tool_name, args)])
        return resp

    res = run_digest(tmp_cfg, "U_5658", "ceo", model=FunctionModel(fn), persist=False, mode="deep")
    assert res.digest.items and any("не прошла автоматическую проверку" in g for g in res.digest.data_gaps)
