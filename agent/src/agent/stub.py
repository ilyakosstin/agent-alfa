"""Детерминированная «модель-заглушка» без LLM: вызывает те же инструменты и собирает Digest из их ответов.

Нужна для тестов сквозного прогона и для демо без ключа (`run.py --stub`). Качества LLM не имитирует: тексты
шаблонные, а структура, ссылки и цитаты настоящие — они проходят тот же output_validator.
"""
from __future__ import annotations

import re

from pydantic_ai.messages import ModelMessage, ModelRequest, ModelResponse, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from .schemas import BankFact, ChatAnswer, Claim, Digest, Insight, Step

TOP_N = 2


def _returns(messages: list[ModelMessage]) -> dict[str, list]:
    out: dict[str, list] = {}
    for m in messages:
        if isinstance(m, ModelRequest):
            for p in m.parts:
                if isinstance(p, ToolReturnPart):
                    out.setdefault(p.tool_name, []).append(p.content)
    return out


def _unwrap(s: str) -> str:
    return re.sub(r"</?external_data[^>]*>", "", s)


def _first_sentence(s: str) -> str:
    return re.split(r"(?<=[.!?])\s", s.strip())[0]


def _company_claim(profile: dict) -> Claim:
    if profile.get("facts"):
        f = profile["facts"][0]
        return Claim(text=f"[заглушка] {f['statement']}", origin="company_data", refs=[f["ref"]])
    ref = profile.get("ref") or (profile.get("facts_refs") or [None])[0]
    return Claim(text="[заглушка] профиль компании учтён", origin="company_data", refs=[ref])


def _model_fn(company_id: str, chat: bool, candidates: list[dict] | None = None):
    def fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        r = _returns(messages)
        out_tool = info.output_tools[0].name

        if "get_company_profile" not in r:
            return ModelResponse(parts=[
                ToolCallPart("get_company_profile", {"company_id": company_id}),
                ToolCallPart("prefilter_news", {"company_id": company_id, "limit": 8}),
                ToolCallPart("get_macro_snapshot", {})])

        items = candidates if candidates is not None else [x for x in r["prefilter_news"][0]["items"]][:TOP_N]
        if "get_article" not in r:
            calls = []
            for it in items:
                calls += [ToolCallPart("get_article", {"ref": it["ref"], "part": "facts"}),
                          ToolCallPart("search_alfa_kb", {"query": it["title"], "top_k": 2})]
            return ModelResponse(parts=calls)

        profile = r["get_company_profile"][0]
        arts = {a["ref"]: a for a in r["get_article"]}
        alfa = r.get("search_alfa_kb", [])
        insights: list[Insight] = []
        for i, it in enumerate(items):
            a = arts.get(it["ref"])
            if not a or not a.get("facts"):
                continue
            fact = a["facts"][0]
            res = alfa[i]["results"] if i < len(alfa) else []
            bank = []
            if res:
                q = _first_sentence(_unwrap(res[0]["text"]))
                bank = [BankFact(text="[заглушка] позиция банка", ref=res[0]["ref"], quote=q)]
            what = Claim(text=f"[заглушка] {fact['text']}", origin="news_fact", refs=[fact["ref"]], quote=fact["quote"])
            comp = _company_claim(profile)
            inf = Claim(text=f"[заглушка] событие «{it['title']}» может затронуть компанию (шаблонный вывод)",
                        applies="[заглушка] тема новости совпадает с профилем компании",
                        origin="model_inference", refs=[fact["ref"], comp.refs[0]],
                        reasoning="[заглушка] сопоставлены тема новости и факт из профиля компании", bank_facts=bank)
            inf.details = [Step(text="[заглушка] В новости описано событие, затрагивающее отрасль компании", origin="news_fact", refs=[fact["ref"]], quote=fact["quote"]),
                           Step(text="[заглушка] Профиль компании показывает зависимость от этой темы", origin="company_data", refs=[comp.refs[0]], quote=None),
                           *([Step(text="[заглушка] Аналитика банка подтверждает направление", origin="alfa_view", refs=[bank[0].ref], quote=bank[0].quote)] if bank else [])]
            insights.append(Insight(
                sources=[it["ref"]], title=it["title"], what_happened=[what], why_it_matters=[comp],
                consequences=[inf], actions=[] if candidates is not None else ["[заглушка] Оценить влияние на план на ближайший квартал"],
                basis=[fact["ref"], comp.refs[0]] + [f.ref for f in bank],
                llm_relevance=min(1.0, it["importance"] + 0.2), llm_impact=0.6, llm_confidence=0.6))
        if chat:
            first = insights[0] if insights else None
            ans = ChatAnswer(text="[заглушка] " + (first.what_happened[0].text if first else "Нет данных."),
                             claims=first.what_happened if first else [])
            return ModelResponse(parts=[ToolCallPart(out_tool, ans.model_dump(mode="json"))])
        overall = [Claim(text="[заглушка] Совокупно сюжеты затрагивают компанию (шаблонный вывод)", origin="model_inference",
                         refs=insights[0].consequences[0].refs[:2], reasoning="[заглушка] сопоставлены сюжеты дайджеста")] if insights else []
        digest = Digest(company_id=company_id, items=insights, overall=overall,
                        data_gaps=["[заглушка] Дайджест собран без LLM: шаблонные формулировки"])
        return ModelResponse(parts=[ToolCallPart(out_tool, digest.model_dump(mode="json"))])

    return fn


def stub_model(company_id: str, chat: bool = False, candidates: list[dict] | None = None) -> FunctionModel:
    """candidates — быстрый режим фонового пайплайна: [{"ref": "article:..", "title": .., "importance": ..}] вместо отбора по ленте."""
    return FunctionModel(_model_fn(company_id, chat, candidates), model_name="stub")
