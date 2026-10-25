"""A/B-тест: отвечает ли модель лучше на экономические вопросы, когда у неё есть доступ к RAG-инструменту
search_economic_knowledge (новая база economic_kb/, собранная из реальных учебников ВШЭ), против того же
вопроса без доступа к инструменту (модель отвечает только по своим "внутренним" знаниям).

Вопросы подобраны так, чтобы правильный ответ требовал конкретной концепции из учебников: эластичность спроса
и перекладывание издержек в цену (Розанова), механизм денежного рынка/ставки (Матвеева), покрытие долга
денежным потоком (корп. финансы), диверсификация и риск концентрации (Розанова), валютный рынок и
противоположная чувствительность экспортёра/импортёра (Матвеева).

Запуск: .venv/bin/python rag_ab_test.py
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

from openai import AsyncOpenAI
from pydantic_ai import Agent, RunContext
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from kb_search import EconomicKB

R = Path(__file__).resolve().parent
OUT = R / "rag_ab_test_results.json"

MODELS = ["google/gemma-4-26b-a4b-it", "z-ai/glm-5.3-flash"]

QUESTIONS = [
    {
        "id": "Q1_elasticity_passthrough",
        "concept": "эластичность спроса / перекладывание издержек в цену (Розанова)",
        "text": ("Крупный ритейлер продуктов питания (товары первой необходимости) и крупный ритейлер бытовой "
                 "электроники одновременно столкнулись с ростом издержек на 10% (сырьё/компоненты подорожали). "
                 "У какого из них выше шанс сохранить маржу, перенеся рост издержек в цены, и почему именно "
                 "так, а не наоборот? Объясни экономический механизм, а не просто констатируй факт."),
    },
    {
        "id": "Q2_leverage_coverage",
        "concept": "покрытие долга денежным потоком / риск дефолта (корп. финансы)",
        "text": ("Компания А имеет долг, составляющий 20% капитала, компания Б — 60% капитала, у обеих "
                 "одинаковый операционный денежный поток. ЦБ повышает ключевую ставку. Почему чувствительность "
                 "чистой прибыли к изменению ставки у этих двух компаний разная, и как это связано с понятием "
                 "покрытия долга денежным потоком?"),
    },
    {
        "id": "Q3_diversification",
        "concept": "диверсификация и риск концентрации (Розанова)",
        "text": ("Компания-холдинг управляет пятью разными направлениями бизнеса в разных отраслях. "
                  "Монопродуктовая компания работает только в одной из этих отраслей. В этой отрасли "
                  "произошёл резкий негативный шок спроса. Почему держателям долга холдинга спокойнее, чем "
                  "держателям долга монопродуктовой компании, даже если доля выручки от пострадавшей отрасли "
                  "у холдинга и монопродуктовой компании в моменте шока была одинаковой?"),
    },
    {
        "id": "Q4_fx_exporter_importer",
        "concept": "валютный рынок, противоположная чувствительность экспортёра/импортёра (Матвеева)",
        "text": ("Рубль ослаб на 15% к доллару за квартал. Компания-экспортёр металла и компания-импортёр "
                  "станков заключили контракты в долларах на одну и ту же сумму. У кого из них вырос "
                  "рублёвый финансовый результат, а у кого упал, и через какой именно рыночный механизм это "
                  "происходит?"),
    },
]


@dataclass
class Deps:
    kb: EconomicKB


def build_agent(model_name: str, with_rag: bool) -> Agent:
    base_url = os.environ.get("LLM_API_BASE_URL", "https://changellenge.up.railway.app/v1")
    api_key = os.environ.get("LLM_API_KEY", "")
    client = AsyncOpenAI(base_url=base_url, api_key=api_key, timeout=90.0, max_retries=1)
    provider = OpenAIProvider(openai_client=client)
    llm = OpenAIChatModel(model_name, provider=provider)

    system = (
        "Ты экономический аналитик банка. Отвечай кратко (4-6 предложений), по существу, объясняя именно "
        "МЕХАНИЗМ (причинно-следственную связь), а не только факт/вывод. Не выдумывай точных цифр, которых "
        "не было в вопросе."
    )
    if with_rag:
        system += (" Перед ответом используй инструмент search_economic_knowledge, чтобы проверить себя по "
                   "базе экономических знаний, и опирайся на найденное в ответе.")

    agent = Agent(llm, deps_type=Deps if with_rag else None, system_prompt=system, retries=1)

    if with_rag:
        @agent.tool
        def search_economic_knowledge(ctx: RunContext[Deps], query: str, k: int = 3) -> list[dict]:
            """Поиск по базе экономических знаний (учебники ВШЭ: макро/микроэкономика, корп. финансы, бухучёт)."""
            return ctx.deps.kb.search(query, k=k)

    return agent


def run_one(model_name: str, with_rag: bool, question: dict, kb: EconomicKB) -> dict:
    agent = build_agent(model_name, with_rag)
    t0 = time.perf_counter()
    try:
        if with_rag:
            result = agent.run_sync(question["text"], deps=Deps(kb=kb))
        else:
            result = agent.run_sync(question["text"])
    except Exception as e:  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {e}", "elapsed_sec": round(time.perf_counter() - t0, 1)}
    out = {"answer": str(result.output), "elapsed_sec": round(time.perf_counter() - t0, 1)}
    try:
        usage = result.usage
        out["requests"] = usage.requests
        out["total_tokens"] = usage.total_tokens
    except Exception as e:  # noqa: BLE001
        out["usage_error"] = f"{type(e).__name__}: {e}"
    return out


def main() -> None:
    assert os.environ.get("LLM_API_KEY"), "нет LLM_API_KEY в окружении"
    kb = EconomicKB()
    results = json.loads(OUT.read_text("utf-8")) if OUT.exists() else {}
    for model in MODELS:
        for q in QUESTIONS:
            for with_rag in (False, True):
                key = f"{model}::{q['id']}::{'rag' if with_rag else 'norag'}"
                if key in results:
                    print(f"skip {key}")
                    continue
                print(f"run {key} ...", flush=True)
                r = run_one(model, with_rag, q, kb)
                results[key] = {**r, "model": model, "question_id": q["id"], "concept": q["concept"], "with_rag": with_rag}
                OUT.write_text(json.dumps(results, ensure_ascii=False, indent=1), "utf-8")
                print(f"  -> {r.get('elapsed_sec')}s, {r.get('total_tokens', '?')} tok"
                     + (f", ERROR: {r['error']}" if "error" in r else ""), flush=True)
    print(f"\nготово: {len(results)} прогонов -> {OUT}")


if __name__ == "__main__":
    main()
