"""Агент присвоения тегов компании (задача 6): PydanticAI-агент, который получает на вход табличные данные
компании (с описаниями полей из конфига), ответы формы, описание и свойства ОКВЭД-группы, графовые признаки —
и, опираясь на экономические знания (RAG economic_kb/), решает, какие теги словаря SPEC_tags.md
(news_rating/resources/tags_spec.json) присвоить компании. Может предлагать SPECIAL (свободные формулировки,
SPEC_tags.md §6.1), когда факт важен, но не выразим фиксированным тегом.

Модель — любая OpenAI-совместимая, настраивается через env (LLM_API_BASE_URL/LLM_API_KEY/LLM_STRONG_MODEL —
те же переменные, что у agent/ и news_parser/, см. agent/.env.example). Без ключа agent.run_sync() не
выполнится — assign_tags() в этом случае поднимет понятную ошибку (см. README.md раздела про запуск).
"""
from __future__ import annotations

import csv
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext

from graph_features import company_graph_profile, load_companies_index
from kb_search import EconomicKB

R = Path(__file__).resolve().parent
DEFAULT_DATASET_DIR = R.parent / "data"


# === статические справочники (грузятся один раз) ================================================================

def _load_json(name: str) -> dict:
    return json.loads((R / name).read_text("utf-8"))


TAGS_SPEC = json.loads((R.parent / "news_rating/resources/tags_spec.json").read_text("utf-8"))
OKVED = _load_json("okved.json")
OKVED_PROPS = _load_json("okved_properties.json")
FIELD_DESCRIPTIONS = _load_json("field_descriptions.json")
FORM_SCHEMA = _load_json("form_schema.json")

TAGS_BY_CODE = {t["code"]: t for t in TAGS_SPEC["tags"]}
SECTIONS_BY_CODE = {s["code"]: s for s in OKVED["sections"]}
DIVISIONS_BY_CODE = {d["code"]: d for d in OKVED["divisions"]}
PROPS_BY_DIVISION = {p["code"]: p for p in OKVED_PROPS["divisions"]}


def okved_section_of(mainokved_code: str) -> str | None:
    div = str(mainokved_code)[:2]
    d = DIVISIONS_BY_CODE.get(div)
    return d["section"] if d else None


# === выходная модель ==============================================================================================

class FixedTagOut(BaseModel):
    code: str = Field(description="Код фиксированного тега в формате facet.CODE, строго из переданного словаря")
    confidence: Literal["high", "medium", "low"]
    evidence: str = Field(description="На основании чего: конкретное поле таблицы / ответ формы / графовый признак / экономическое рассуждение")


class SpecialTagOut(BaseModel):
    text: str = Field(description="2-7 слов, именная группа, без цифр, без отрицаний, без глаголов в личной форме (SPEC_tags.md §6.1)")
    evidence: str


class CompanyTagResult(BaseModel):
    company_id: str
    okved_code: str
    okved_section: str | None
    fixed: list[FixedTagOut]
    specials: list[SpecialTagOut]
    reasoning_summary: str = Field(description="2-4 предложения: ключевая логика решений, какие приоры подтверждены/опровергнуты данными")


# === инструменты агента ===========================================================================================

@dataclass
class AgentDeps:
    kb: EconomicKB


REQUEST_TIMEOUT_SEC = 120.0  # таймаут одного HTTP-вызова к LLM API — без него зависший/непослушный ответ сервера блокирует процесс бессрочно


def _build_agent(model_name: str | None = None, *, with_rag: bool = True, cost_sink: list[float] | None = None) -> Agent[AgentDeps, CompanyTagResult]:
    import httpx
    from openai import AsyncOpenAI
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider

    base_url = os.environ.get("LLM_API_BASE_URL", "https://changellenge.up.railway.app/v1")
    api_key = os.environ.get("LLM_API_KEY", "")
    model = model_name or os.environ.get("LLM_STRONG_MODEL", "z-ai/glm-5.3-flash")

    http_client = None
    if cost_sink is not None:
        async def _capture_cost(response: httpx.Response) -> None:
            # шлюз кейса кладёт фактическую стоимость вызова в usage.cost сырого JSON-ответа;
            # pydantic-ai это поле не прокидывает (своя ценовая база, не знает кастомный шлюз) — перехватываем сами.
            await response.aread()
            try:
                cost = response.json().get("usage", {}).get("cost")
                if cost is not None:
                    cost_sink.append(float(cost))
            except Exception:  # noqa: BLE001
                pass
        http_client = httpx.AsyncClient(event_hooks={"response": [_capture_cost]}, timeout=REQUEST_TIMEOUT_SEC)

    client = AsyncOpenAI(base_url=base_url, api_key=api_key, timeout=REQUEST_TIMEOUT_SEC, max_retries=1, http_client=http_client)
    provider = OpenAIProvider(openai_client=client)
    llm = OpenAIChatModel(model, provider=provider)

    agent = Agent(
        llm,
        deps_type=AgentDeps,
        output_type=CompanyTagResult,
        retries=2,
        system_prompt=(
            "Ты — экономический аналитик банка. По данным о компании (таблица + анкета + контекст ОКВЭД) "
            "определи теги словаря SPEC_tags.md, которые характеризуют компанию.\n\n"
            "ПРАВИЛА:\n"
            "1. Используй ТОЛЬКО коды тегов, явно перечисленные в блоке «СЛОВАРЬ ТЕГОВ» контекста (или найденные "
            "инструментом lookup_tag) — не изобретай коды.\n"
            "2. Только положительные теги: присваивай тег, если свойство ПОДТВЕРЖДЕНО (таблицей, анкетой или "
            "уверенным экономическим выводом) — отсутствие данных не повод ни присваивать, ни отрицать тег.\n"
            "3. Не больше ОДНОГО тега из одной exclusive_group (например, не более одного тега stage, не более "
            "одного тега ownership).\n"
            "4. Если свойство важно, но не выражается словарём — предложи SPECIAL: именная группа 2-7 слов, "
            "БЕЗ цифр, БЕЗ отрицаний («не», «нет», «без»...), БЕЗ глаголов в личной форме (не «импортирует "
            "оборудование», а «импорт оборудования»).\n"
            "5. confidence=high — прямой факт из таблицы/анкеты; medium — уверенный вывод из нескольких "
            "признаков; low — экономическое рассуждение по приору отрасли без прямого подтверждения.\n"
            "6. Приоры из okved_properties.json — это ТИПИЧНОЕ для отрасли, не факт об этой конкретной "
            "компании: подтверждай их данными компании, а не копируй автоматически."
            + ("\n7. Используй search_economic_knowledge, если нужно понять экономический механизм (например, "
               "почему валютный долг — риск, или что означает высокая концентрация контрагента) перед тем как "
               "дать обоснование evidence." if with_rag else
               "\n7. Рассуждай по своим знаниям экономики — инструмента поиска по базе знаний в этом прогоне нет.")
        ),
    )

    if with_rag:
        @agent.tool
        def search_economic_knowledge(ctx: RunContext[AgentDeps], query: str, k: int = 3) -> list[dict]:
            """Семантический поиск по базе знаний об экономике РФ (ключевая ставка, валютный риск, санкции,
            регулирование, рынок труда, логистика и т.д.) — используй, чтобы обосновать вывод экономической логикой."""
            return ctx.deps.kb.search(query, k=k)

    @agent.tool_plain
    def lookup_tag(keyword: str) -> list[dict]:
        """Поиск тегов словаря tags_spec по подстроке в коде, фасете или описании — используй, если не уверен
        в точном коде тега."""
        kw = keyword.lower()
        return [{"code": t["code"], "facet": t["facet"], "description": t["description"], "exclusive_group": t.get("exclusive_group")}
                for t in TAGS_SPEC["tags"] if kw in t["code"].lower() or kw in t["facet"].lower() or kw in t["description"].lower()][:15]

    return agent


# === сборка контекста (детерминированно, без LLM) =================================================================

def _format_table_section(row: dict) -> str:
    lines = ["## Табличные данные компании (df_Uid_data_hack.csv)"]
    for f in FIELD_DESCRIPTIONS["tables"]["df_Uid_data_hack.csv"]["fields"]:
        name = f["field"]
        val = row.get(name)
        if val in (None, ""):
            continue
        lines.append(f"- **{name}** = `{val}` — {f['description']}")
    return "\n".join(lines)


def _format_okved_section(mainokved_code: str, mainokved_name: str) -> str:
    sec_code = okved_section_of(mainokved_code)
    sec = SECTIONS_BY_CODE.get(sec_code or "", {})
    div = DIVISIONS_BY_CODE.get(str(mainokved_code)[:2], {})
    lines = ["## Отрасль (ОКВЭД)",
             f"Код: {mainokved_code} — {mainokved_name}",
             f"Раздел {sec_code}: {sec.get('name', '?')}. {sec.get('description', '')}",
             f"Класс {div.get('code', '?')}: {div.get('name', '?')}. {div.get('description', '')}"]
    props = PROPS_BY_DIVISION.get(str(mainokved_code)[:2])
    if props:
        lines.append("\n### Типичные свойства этого класса ОКВЭД (приор, требует подтверждения данными компании)")
        lines.append(f"Типичные теги: {', '.join(props['typical_tags_spec']) or '—'}")
        lines.append(f"Типичное регулирование: {', '.join(props['typical_regulation']) or '—'}")
        lines.append(f"Макрофакторы: {', '.join(props['macro_drivers'])}")
        lines.append(f"Примечание: {props['note']}")
    else:
        lines.append("\n(Для этого класса нет детального приора в okved_properties.json — опирайся на раздел и economic_kb/okved_macro_overview.md)")
    return "\n".join(lines)


def _format_form_section(form_answers: dict, sec_code: str | None) -> str:
    lines = ["## Ответы формы клиента"]
    branch_name = FORM_SCHEMA["okved_section_to_branch"].get(sec_code or "", "generic")
    all_qs = {q["id"]: q for q in FORM_SCHEMA["core_questions"]} | {q["id"]: q for q in FORM_SCHEMA["branch_questions"].get(branch_name, [])}
    for qid, ans in form_answers.items():
        q = all_qs.get(qid)
        if not q:
            continue
        lines.append(f"- [{qid}] {q['text']} → {ans}")
    return "\n".join(lines)


def _format_graph_section(graph: dict) -> str:
    cp, lf, hints = graph["counterparties"], graph["links"], graph["tag_hints"]
    lines = ["## Графовые признаки (платежи + связи через физлиц)",
             f"Поставщиков в данных: {cp['n_suppliers']}, покупателей: {cp['n_buyers']}, "
             f"доля крупнейшего контрагента в обороте: {cp['top_counterparty_share']:.0%}",
             f"Доля контрагентов с признаком ВЭД (ФТС): {cp['share_counterparties_with_fts']:.0%}",
             f"Размер группы компаний (GROUP_ID): {lf['group_size']}, связано через физлиц: {lf['linked_by_people']}"]
    if hints:
        lines.append("\nПодсказки-кандидаты из графа (проверь и реши, принимать ли):")
        for h in hints:
            lines.append(f"- {h['tag']} (confidence={h['confidence']}): {h['evidence']}")
    return "\n".join(lines)


def _format_tags_dictionary() -> str:
    lines = ["## СЛОВАРЬ ТЕГОВ (facet.CODE — description; [exclusive_group])"]
    by_facet: dict[str, list[dict]] = {}
    for t in TAGS_SPEC["tags"]:
        by_facet.setdefault(t["facet"], []).append(t)
    for facet, tags in by_facet.items():
        lines.append(f"\n### {facet}")
        for t in tags:
            eg = f" [excl:{t['exclusive_group']}]" if t.get("exclusive_group") else ""
            lines.append(f"- {facet}.{t['code']} — {t['description']}{eg}")
    return "\n".join(lines)


def build_context(row: dict, form_answers: dict, graph: dict) -> str:
    sec_code = okved_section_of(row.get("MAINOKVED_CODE", ""))
    parts = [
        _format_table_section(row),
        _format_okved_section(row.get("MAINOKVED_CODE", ""), row.get("MAINOKVED_NAME", "")),
        _format_form_section(form_answers, sec_code),
        _format_graph_section(graph),
        _format_tags_dictionary(),
    ]
    return "\n\n".join(parts)


# === оркестрация ===================================================================================================

def load_company_row(cid: str, dataset_dir: Path) -> dict:
    with (dataset_dir / "df_Uid_data_hack.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter=";"):
            if row["SYNTHETIC_U"] == cid:
                return row
    raise KeyError(f"компания {cid} не найдена в {dataset_dir}/df_Uid_data_hack.csv")


_kb_singleton: EconomicKB | None = None


def _kb() -> EconomicKB:
    global _kb_singleton
    if _kb_singleton is None:
        _kb_singleton = EconomicKB()
    return _kb_singleton


def assign_tags(cid: str, form_answers: dict, dataset_dir: Path = DEFAULT_DATASET_DIR, model_name: str | None = None) -> CompanyTagResult:
    """Главная точка входа: company_id + ответы формы -> CompanyTagResult. Требует LLM_API_KEY в окружении."""
    return assign_tags_with_meta(cid, form_answers, dataset_dir, model_name)[0]


def assign_tags_with_meta(cid: str, form_answers: dict, dataset_dir: Path = DEFAULT_DATASET_DIR,
                          model_name: str | None = None, *, with_rag: bool = True) -> tuple[CompanyTagResult, dict]:
    """Как assign_tags, но дополнительно возвращает метаданные прогона (токены, реальная стоимость в руб.,
    включён ли RAG) — используется для сравнительных тестов (rag_tag_extraction_ab_test.py)."""
    row = load_company_row(cid, dataset_dir)
    graph = company_graph_profile(cid, str(dataset_dir))
    context = build_context(row, form_answers, graph)
    cost_sink: list[float] = []
    agent = _build_agent(model_name, with_rag=with_rag, cost_sink=cost_sink)
    result = agent.run_sync(context, deps=AgentDeps(kb=_kb()))
    usage = result.usage
    meta = {"with_rag": with_rag, "input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens,
           "total_tokens": usage.input_tokens + usage.output_tokens, "requests": usage.requests,
           "cost_rub": round(sum(cost_sink), 6), "n_cost_calls": len(cost_sink)}
    return result.output, meta


if __name__ == "__main__":
    import sys
    cid = sys.argv[1] if len(sys.argv) > 1 else None
    if not cid:
        raise SystemExit("usage: python tag_agent.py <SYNTHETIC_U> [form_answers.json]")
    form = json.loads(Path(sys.argv[2]).read_text("utf-8")) if len(sys.argv) > 2 else {}
    out = assign_tags(cid, form)
    print(out.model_dump_json(indent=2))
