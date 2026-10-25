"""Собирает result.md из РЕАЛЬНЫХ ответов LLM-агента (_live_results.json, см. run_live.py), а не из ручного
прохождения (это делал _build_results.py на старте, пока не было ключа — тот файл сохранён для истории).

Валидация программная: код тега существует в tags_spec.json, не более одного тега на exclusive_group,
SPECIAL проходит грубую проверку формата (2-7 слов, без цифр). Нарушения не отбрасываются молча — отмечаются
в самом result.md как находки ревью (агент — не безошибочный оракул, важно показывать, где он ошибся).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

R = Path(__file__).resolve().parent
TAGS_SPEC = json.loads((R.parent / "news_rating/resources/tags_spec.json").read_text("utf-8"))
TAGS_BY_CODE = {t["code"]: t for t in TAGS_SPEC["tags"]}
LIVE = json.loads((R / "_live_results.json").read_text("utf-8"))

COMPANY_META = {
    "U_1595": ("Торговля розничная одеждой", "Москва", "16.5"),
    "U_44792": ("Разработка ПО", "Москва", "15.8"),
    "U_68157": ("Строительство жилых и нежилых зданий", "Вологодская область", "16.2"),
    "U_3642": ("Операции с недвижимым имуществом", "Москва", "24.7"),
    "U_3263": ("Грузоперевозки автотранспортом", "Республика Татарстан", "32.3"),
    "U_212593": ("Рестораны и кафе", "Москва", "26.9"),
    "U_177693": ("Выращивание овощей", "Москва", "2.4"),
    "U_211": ("Общая врачебная практика", "Москва", "8.2"),
    "U_61318": ("Производство металлопрофиля", "Приморский край", "3.75"),
}
ORDER = list(COMPANY_META)

FACET_RU = {
    "industry": "industry — отрасль (ОКВЭД)", "sales_model": "sales_model — модель продаж",
    "supply_chain": "supply_chain — цепочка поставок", "finance": "finance — финансовое положение",
    "stage": "stage — стадия развития", "scale_group": "scale_group — масштаб и структура",
    "ownership": "ownership — собственность", "regulation": "regulation — регулирование",
    "geography": "geography — география",
}


def split_code(full: str) -> tuple[str, str]:
    """'industry.RETAIL' -> ('industry', 'RETAIL'). Если без точки — пытаемся найти код как есть."""
    if "." in full:
        facet, _, bare = full.partition(".")
        return facet, bare
    return "", full


def validate(cid: str, res: dict) -> list[str]:
    issues = []
    if "error" in res:
        return [f"компания не посчитана: {res['error']}"]
    seen_groups: dict[str, str] = {}
    for t in res.get("fixed", []):
        facet, bare = split_code(t["code"])
        tag = TAGS_BY_CODE.get(bare)
        if tag is None:
            issues.append(f"неизвестный код тега: {t['code']!r}")
            continue
        if facet and facet != tag["facet"]:
            issues.append(f"{t['code']!r}: указан facet={facet!r}, а в словаре facet={tag['facet']!r}")
        eg = tag.get("exclusive_group")
        if eg:
            if eg in seen_groups and seen_groups[eg] != bare:
                issues.append(f"нарушение exclusive_group {eg!r}: {seen_groups[eg]} и {bare}")
            seen_groups[eg] = bare
    for s in res.get("specials", []):
        words = s["text"].split()
        if not (2 <= len(words) <= 7):
            issues.append(f"SPECIAL {s['text']!r}: {len(words)} слов, вне 2-7")
        if re.search(r"\d", s["text"]):
            issues.append(f"SPECIAL {s['text']!r}: содержит цифры")
    return issues


def render_company(cid: str) -> str:
    name, region, revenue = COMPANY_META[cid]
    res = LIVE[cid]
    lines = [f"### {cid} — {name}", f"ОКВЭД {res.get('okved_code', '?')} (раздел {res.get('okved_section', '?')}) · {region} · выручка ≈{revenue} млрд ₽\n"]
    if "error" in res:
        lines.append(f"**⚠️ Не посчитано агентом:** {res['error']}\n")
        return "\n".join(lines)
    issues = validate(cid, res)
    lines.append("**Присвоенные fixed-теги (реальный ответ модели):**\n")
    lines.append("| Тег | Увер. | Основание (как дала модель) |")
    lines.append("|---|---|---|")
    for t in res["fixed"]:
        facet, bare = split_code(t["code"])
        lines.append(f"| `{t['code']}` | {t['confidence']} | {t['evidence']} |")
    if res.get("specials"):
        lines.append("\n**SPECIAL:**\n")
        lines.append("| Текст | Основание |")
        lines.append("|---|---|")
        for s in res["specials"]:
            lines.append(f"| «{s['text']}» | {s['evidence']} |")
    lines.append(f"\n**Рассуждение модели:** {res.get('reasoning_summary', '—')}")
    if issues:
        lines.append("\n**⚠️ Находки программной проверки (не исправлено, показано как есть):**")
        for i in issues:
            lines.append(f"- {i}")
    return "\n".join(lines)


def render_tag_catalog() -> str:
    lines = ["## Приложение: полный каталог тегов словаря `tags_spec.json` (108 тегов)\n"]
    by_facet: dict[str, list[dict]] = {}
    for t in TAGS_SPEC["tags"]:
        by_facet.setdefault(t["facet"], []).append(t)
    for facet in ["industry", "sales_model", "supply_chain", "finance", "stage", "scale_group", "ownership", "regulation", "geography"]:
        tags = by_facet[facet]
        lines.append(f"### {FACET_RU[facet]} ({len(tags)})\n")
        lines.append("| Код | Родитель | Excl. группа | Описание |")
        lines.append("|---|---|---|---|")
        for t in tags:
            lines.append(f"| `{facet}.{t['code']}` | {t['parent'] or '—'} | {t['exclusive_group'] or '—'} | {t['description']} |")
        lines.append("")
    return "\n".join(lines)


HEADER = """# result.md — теги тестовой выборки компаний (реальные ответы LLM-агента)

9 реальных строк из `data/df_Uid_data_hack.csv` (разные ОКВЭД-группы: торговля, ИТ, строительство,
недвижимость, транспорт, общепит, сельское хозяйство, здравоохранение, металлургия), придуманные, но
правдоподобные ответы формы (`run_test_sample.py: COMPANIES`), прогнаны через **реальный вызов**
`tag_agent.assign_tags()` (`pydantic_ai.Agent.run_sync`, модель `z-ai/glm-5.3-flash` через API кейса,
см. `run_live.py`) — не ручное рассуждение, как в более раннем прогоне (сохранён в `_build_results.py` /
истории `result.md` для сравнения).

## Как это было посчитано

1. `run_live.py` вызвал `tag_agent.assign_tags(company_id, form_answers)` для каждой из 9 компаний — тот же
   код, что в [`README.md`](README.md) описан как «реальный вызов».
2. Один вызов (`U_3263`, грузоперевозки) завис на первой попытке прогона дольше 45 минут без таймаута —
   причина и исправление (`AsyncOpenAI(timeout=120s)` + watchdog в `run_live.py`) описаны в
   [`WORK_REPORT.md`](WORK_REPORT.md). После исправления и повторного запуска (прогон идемпотентен —
   пропускает уже готовые записи) `U_3263` посчиталась штатно.
3. Результат каждой компании провалидирован программно (`build_live_result.py: validate()`): код тега должен
   существовать в `tags_spec.json`, facet в коде должен совпадать с facet в словаре, не более одного тега на
   `exclusive_group`, SPECIAL — 2-7 слов без цифр. Найденные нарушения **не скрыты** — показаны прямо в
   карточке компании как находки проверки.

Код генерации контекста (`build_context`) идентичен для обоих прогонов (ручного и реального) — отличается
только то, кто принимает финальное решение: человек по тем же правилам или модель.
"""


def main() -> None:
    all_issues: dict[str, list[str]] = {}
    for cid in ORDER:
        res = LIVE.get(cid, {"error": "нет записи в _live_results.json"})
        issues = validate(cid, res)
        if issues:
            all_issues[cid] = issues

    parts = [HEADER, "## Теги по компаниям\n"]
    for cid in ORDER:
        parts.append(render_company(cid))
        parts.append("\n---\n")
    parts.append(render_tag_catalog())
    (R / "result.md").write_text("\n".join(parts), "utf-8")

    n_fixed = sum(len(LIVE.get(c, {}).get("fixed", [])) for c in ORDER)
    n_special = sum(len(LIVE.get(c, {}).get("specials", [])) for c in ORDER)
    n_errors = sum(1 for c in ORDER if "error" in LIVE.get(c, {}))
    print(f"result.md записан: {len(ORDER)} компаний, {n_fixed} fixed-тегов, {n_special} SPECIAL, "
          f"{n_errors} не посчитано, замечаний проверки: {sum(len(v) for v in all_issues.values())}")
    if all_issues:
        print("\nНайдены замечания проверки:")
        for cid, issues in all_issues.items():
            for i in issues:
                print(f"  {cid}: {i}")


if __name__ == "__main__":
    main()
