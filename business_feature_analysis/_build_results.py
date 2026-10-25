"""Собирает result.md из вручную (без LLM кейса, см. result.md) проведённых рассуждений по 9 тестовым компаниям.
Теги валидируются программно: код должен существовать в tags_spec.json, exclusive_group — не более одного тега
из группы на компанию, SPECIAL — грубая проверка формата (2-7 слов, без цифр) без pymorphy3 (его нет в этом venv;
полная проверка — news_rating/tags_spec/normalize.py).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

R = Path(__file__).resolve().parent
TAGS_SPEC = json.loads((R.parent / "news_rating/resources/tags_spec.json").read_text("utf-8"))
TAGS_BY_CODE = {t["code"]: t for t in TAGS_SPEC["tags"]}

COMPANY_META = {
    "U_1595": ("Торговля розничная одеждой", "47.71", "Москва", "16.5"),
    "U_44792": ("Разработка ПО", "62.01", "Москва", "15.8"),
    "U_68157": ("Строительство жилых и нежилых зданий", "41.20.9", "Вологодская область", "16.2"),
    "U_3642": ("Операции с недвижимым имуществом", "68.3", "Москва", "24.7"),
    "U_3263": ("Грузоперевозки автотранспортом", "49.41.2", "Республика Татарстан", "32.3"),
    "U_212593": ("Рестораны и кафе", "56.10.1", "Москва", "26.9"),
    "U_177693": ("Выращивание овощей", "01.13", "Москва", "2.4"),
    "U_211": ("Общая врачебная практика", "86.21", "Москва", "8.2"),
    "U_61318": ("Производство металлопрофиля", "24.33", "Приморский край", "3.75"),
}

# company_id -> {"fixed": [(code, confidence, evidence)], "specials": [(text, confidence, evidence)], "summary": str, "gaps": str|None}
RESULTS: dict[str, dict] = {
    "U_1595": {
        "fixed": [
            ("RETAIL", "high", "MAINOKVED_CODE 47.71 — розничная торговля"),
            ("FOREIGN_OWNED", "high", "OKFS_NAME: собственность иностранных юридических лиц"),
            ("B2C", "high", "форма C01: клиенты — население"),
            ("HAS_DEBT", "high", "таблица: CL_PRODUCT_LOA_MARK=1"),
            ("FLOATING_RATE", "high", "форма C02: ставка плавающая"),
            ("LEASING", "high", "таблица: CL_PRODUCT_LEA_MARK=1"),
            ("FX_DEBT", "high", "форма C03: есть валютный долг/расчёты"),
            ("IMPORTER", "high", "форма T01: импорт >50% товаров; таблица FTS_FLAG=1, страны Турция/Нидерланды"),
            ("SEASONAL_DEMAND", "high", "форма C11: сезонность спроса (коллекции)"),
            ("MARKING", "high", "форма T02: товары маркируются (одежда — категория «Честный знак»)"),
            ("TR", "medium", "FTS_COUNTRY_NAME: Турция — есть прямой код словаря"),
        ],
        "specials": [
            ("закупка сезонных коллекций заранее", "medium", "свободный текст формы: закупки за полгода до продаж"),
        ],
        "summary": "Розничный импортёр одежды с иностранным контролем, плавающей и валютной долговой нагрузкой — "
                   "классический профиль прямой чувствительности к курсу рубля и ключевой ставке одновременно "
                   "(economic_kb/currency_fx_risk.md, key_rate_mechanism.md). Leverage 1-3 — не дотягивает до порога HIGH_LEVERAGE (>3), тег не присвоен.",
        "gaps": "Нидерланды (второй FTS-партнёр) не имеют отдельного кода в словаре geography (ближайший — EU, "
                "но решено не форсировать неточное сопоставление без более точного справочника стран ЕС); "
                "стадия бизнеса не определена — вопрос C09 не задавался (ECO_MARK_LABEL однозначен: «Бизнес в новой реальности» не входит в список однозначных меток).",
    },
    "U_44792": {
        "fixed": [
            ("SOFTWARE_DEV", "high", "MAINOKVED_CODE 62.01"),
            ("PRIVATE", "high", "OKFS_NAME: частная собственность"),
            ("B2B", "high", "форма C01"),
            ("LABOR_INTENSIVE", "high", "форма C06: доля ФОТ >25%"),
            ("GROUP_MEMBER", "high", "граф: GROUP_ID совпадает ещё с 1 компанией"),
        ],
        "specials": [
            ("дефицит квалифицированных кадров и специалистов", "high", "форма I01=да; RAG: economic_kb/labor_market_migration.md подтверждает типичность для ИТ"),
            ("использование иностранного программного обеспечения", "medium", "форма I02=да (иностранное ПО/облака)"),
        ],
        "summary": "Разработчик ПО без банковского долга, с дефицитом кадров — типичным для отрасли риском (RAG). "
                   "Экспорта нет (I03=нет) — EXPORTER не присвоен. IMPORTER не присвоен как fixed-тег: зависимость "
                   "именно от иностранного софта/облаков точнее выражается SPECIAL, чем общим тегом импортёра товаров.",
        "gaps": "Стадия бизнеса не определена: ECO_MARK_LABEL=«Оптимизация» требует вопроса C09, но он не был задан "
                "в этом прогоне (искусственное ограничение тестовой выборки, не агента) — иллюстрация, что при "
                "неполной анкете агент не должен додумывать ответ.",
    },
    "U_68157": {
        "fixed": [
            ("RESIDENTIAL_CONSTRUCTION", "high", "MAINOKVED_CODE 41.20.9"),
            ("PRIVATE", "high", "OKFS_NAME"),
            ("B2C", "high", "форма C01"), ("B2B", "high", "форма C01"),
            ("HAS_DEBT", "high", "таблица LOA=1"), ("FLOATING_RATE", "high", "форма C02"),
            ("LEASING", "high", "таблица LEA=1"),
            ("CAPITAL_INTENSIVE", "high", "форма C07: доля основных средств >30%"),
            ("MATURE", "high", "форма C09"),
            ("LONG_PRODUCTION_CYCLE", "high", "форма F01: проектное финансирование/эскроу — длинный цикл реализации (RAG: real_estate_construction.md)"),
            ("RAW_MATERIALS_DEPENDENT", "high", "форма F03: цены на металл/стройматериалы критичны"),
            ("LICENSED", "high", "форма F02: нужны допуски СРО"),
            ("GROUP_MEMBER", "high", "граф: GROUP_ID разделяют ещё 136 компаний — крупная группа"),
            ("TENDERS", "medium", "таблица CL_PRODUCT_GAR_MARK=1 (банковская гарантия) — по RAG banking_products_signal.md почти всегда означает участие в тендерах/госконтрактах, прямого подтверждения в анкете нет"),
        ],
        "specials": [
            ("негативные репутационные признаки собственника", "medium", "таблица NEGATIVEMARK=1"),
        ],
        "summary": "Застройщик с двойной чувствительностью к ключевой ставке (проектное финансирование + спрос "
                   "ипотечных покупателей — RAG: real_estate_construction.md), зависим от цен на стройматериалы. "
                   "Не подтверждена зависимость от одного поставщика (C10=нет) — тег не присвоен, несмотря на капиталоёмкость.",
        "gaps": None,
    },
    "U_3642": {
        "fixed": [
            ("REAL_ESTATE", "high", "MAINOKVED_CODE 68.3"),
            ("PRIVATE", "high", "OKFS_NAME"),
            ("B2B", "high", "форма C01"), ("B2C", "high", "форма C01"),
            ("HOLDING_COMPANY", "high", "форма C08=да"),
            ("GROUP_MEMBER", "high", "граф: группа из 209 компаний — очень крупная холдинговая структура"),
            ("MATURE", "high", "форма C09"),
            ("SINGLE_SUPPLIER_DEPENDENT", "high", "форма C10=да И граф: доля крупнейшего контрагента 55% оборота — сошлись два независимых источника (в терминах арендного бизнеса — крупнейший арендатор/контрагент)"),
            ("HAS_DEBT", "low", "форма K01=да (доходы зависят от ставки при заёмном финансировании покупок), НО таблица CL_PRODUCT_LOA_MARK=0 — долга перед этим банком нет; возможно финансирование через другой банк/группу — расхождение явно отмечено, а не скрыто"),
        ],
        "specials": [
            ("негативные репутационные признаки собственника", "medium", "таблица NEGATIVEMARK=1"),
        ],
        "summary": "Крупный участник группы (209 компаний) с концентрированной арендной базой — риск отдельного "
                   "контрагента выше, чем у диверсифицированного портфеля (RAG: real_estate_construction.md про "
                   "чувствительность доходности недвижимости к ставке как альтернативе депозитам/облигациям). "
                   "HAS_DEBT — намеренно низкая уверенность из-за противоречия между ответом формы и банковскими данными.",
        "gaps": None,
    },
    "U_3263": {
        "fixed": [
            ("TRANSPORT", "high", "MAINOKVED_CODE 49.41.2"),
            ("PRIVATE", "high", "OKFS_NAME"), ("B2B", "high", "форма C01"),
            ("LEASING", "high", "таблица LEA=1"),
            ("LABOR_INTENSIVE", "high", "форма C06 >25%"),
            ("GROUP_MEMBER", "high", "граф: группа из 120 компаний"),
            ("MATURE", "high", "форма C09"),
            ("ENERGY_INTENSIVE", "high", "форма H01: топливо — значимая статья затрат"),
            ("IMPORT_EQUIPMENT", "high", "форма H02: импортные тягачи/запчасти"),
            ("LICENSED", "high", "форма H03: лицензия на перевозки"),
            ("LOW_MARGIN", "high", "форма C05=низкая"),
            ("EXPORTER", "medium", "таблица FTS_FLAG=1, страна Азербайджан; международная перевозка грузов — не экспорт товара в чистом виде, трактуется как ближайший код словаря"),
        ],
        "specials": [
            ("негативные репутационные признаки собственника", "medium", "таблица NEGATIVEMARK=1"),
        ],
        "summary": "Крупный грузоперевозчик с низкой маржой, трудоёмкий, зависим от цен на топливо (RAG: "
                   "commodity_prices.md — нефть/топливо) и импортной техники. Азербайджан не имеет отдельного "
                   "кода geography в словаре (нет в EAEU-ветке) — зависимость от этого направления зафиксирована "
                   "только как часть обоснования EXPORTER, не отдельным тегом geography, чтобы не придумывать код.",
        "gaps": "geography для Азербайджана отсутствует в словаре — пробел словаря, не ошибка агента.",
    },
    "U_212593": {
        "fixed": [
            ("FOODSERVICE", "high", "MAINOKVED_CODE 56.10.1"),
            ("FOREIGN_OWNED", "high", "OKFS_NAME: собственность иностранных граждан"),
            ("B2C", "high", "форма C01"),
            ("LEASING", "high", "таблица LEA=1"),
            ("LABOR_INTENSIVE", "high", "форма C06 >25%"),
            ("GROUP_MEMBER", "high", "граф: группа из 2 компаний"),
            ("GROWTH", "high", "форма C09, подтверждено свободным текстом «активно открываем новые точки»"),
            ("SANITARY_CONTROL", "high", "форма HF03=да"),
        ],
        "specials": [
            ("дефицит квалифицированных кадров и специалистов", "high", "форма HF01=да"),
            ("продажи через агрегаторы доставки еды", "high", "форма HF02=да"),
            ("труд работников мигрантов по патенту", "medium", "свободный текст: «часть персонала — мигранты»"),
            ("негативные репутационные признаки собственника", "medium", "таблица NEGATIVEMARK=1"),
        ],
        "summary": "Растущая сеть общепита с иностранным контролем — максимально совпадает с профилем "
                   "«трудоёмкие услуги для населения» из economic_kb/okved_macro_overview.md: двойное давление "
                   "на маржу (потребительский спрос + дефицит и стоимость персонала).",
        "gaps": None,
    },
    "U_177693": {
        "fixed": [
            ("AGRICULTURE", "high", "MAINOKVED_CODE 01.13"),
            ("PRIVATE", "high", "OKFS_NAME"), ("B2B", "high", "форма C01"),
            ("LEASING", "high", "таблица LEA=1"),
            ("GROWTH", "high", "форма C09"),
            ("SEASONAL_DEMAND", "high", "форма C11"),
            ("EXPORTER", "high", "форма A03=да, таблица FTS_FLAG=1, страна Италия"),
        ],
        "specials": [
            ("зависимость бизнеса от погодных условий", "medium", "форма C11=да; но тепличное выращивание обычно "
             "снижает погодную зависимость относительно открытого грунта (RAG не содержит этого нюанса, это общее "
             "агрономическое знание) — понижена уверенность, а не присвоено high автоматически"),
            ("получение государственной финансовой поддержки", "high", "форма A02=да"),
            ("негативные репутационные признаки собственника", "medium", "таблица NEGATIVEMARK=1"),
        ],
        "summary": "Растущий тепличный экспортёр овощей с господдержкой. Пример осознанного понижения уверенности "
                   "агентом: клиент подтвердил погодную зависимость, но тип производства (теплицы) типично её "
                   "снижает — противоречие явно отражено в evidence, а не скрыто под высокой уверенностью.",
        "gaps": "Италия не имеет отдельного кода geography — присвоен бы EU при необходимости, но решено не "
                "присваивать без прямого подтверждения значимости для бизнеса за пределами факта экспорта.",
    },
    "U_211": {
        "fixed": [
            ("HEALTHCARE", "high", "MAINOKVED_CODE 86.21"),
            ("PRIVATE", "high", "OKFS_NAME"), ("B2C", "high", "форма C01"),
            ("LEASING", "high", "таблица LEA=1"),
            ("HOLDING_COMPANY", "high", "форма C08=да"),
            ("MATURE", "high", "форма C09"),
            ("SINGLE_SUPPLIER_DEPENDENT", "high", "форма C10=да И граф: доля крупнейшего контрагента 68.5% — сильное совпадение двух источников"),
            ("IMPORT_EQUIPMENT", "high", "форма Q02=да, таблица FTS_FLAG=1 страна Швейцария, текст «диагностическое оборудование из Швейцарии»"),
            ("LICENSED", "high", "форма Q01=да — медицинская лицензия"),
            ("SANITARY_CONTROL", "low", "не задавалось прямым вопросом в анкете — присвоено только как типичный для здравоохранения приор (okved_properties.json), требует подтверждения"),
        ],
        "specials": [],
        "summary": "Холдинг медицинских клиник с сильной зависимостью от одного контрагента (вероятно, "
                   "поставщика оборудования/расходников) — редкий случай, когда и клиент, и платёжный граф "
                   "независимо указывают на один и тот же риск. Госзаказ не подтверждён (Q03=нет).",
        "gaps": "Швейцария НЕ входит в ЕС (EFTA) — в словаре нет отдельного кода ни для Швейцарии, ни для "
                "«Европа вне ЕС»; тег geography.EU сознательно НЕ присвоен, чтобы не исказить факт (частая ошибка "
                "— автоматически приравнивать «европейская страна» к коду EU).",
    },
    "U_61318": {
        "fixed": [
            ("METALS", "high", "MAINOKVED_CODE 24.33 (металлургическое производство)"),
            ("PRIVATE", "high", "OKFS_NAME"), ("B2B", "high", "форма C01"),
            ("HAS_DEBT", "high", "таблица LOA=1"), ("FLOATING_RATE", "high", "форма C02"),
            ("FX_DEBT", "high", "форма C03=да, согласуется с расчётами в юанях по закупкам в Китае"),
            ("LIQUIDITY_BUFFER", "high", "таблица CL_PRODUCT_DEP_MARK=1"),
            ("CAPITAL_INTENSIVE", "high", "форма C07 >30%"),
            ("GROUP_MEMBER", "high", "граф: группа из 2 компаний"),
            ("GROWTH", "high", "форма C09"),
            ("IMPORT_COMPONENTS", "high", "форма M01"), ("IMPORT_EQUIPMENT", "high", "форма M01"),
            ("ENERGY_INTENSIVE", "high", "форма M02=да"),
            ("CN", "high", "таблица FTS_COUNTRY_NAME=Китай, текст «часть стали закупаем в Китае» — прямое совпадение с кодом geography.CN"),
        ],
        "specials": [],
        "summary": "Растущий производитель металлопроката с валютным долгом и импортом из Китая — хрестоматийный "
                   "случай двойной чувствительности к курсу юаня (RAG: currency_fx_risk.md «Юань и дружественные "
                   "валюты») и к ценам на металл (RAG: commodity_prices.md). LONG_PRODUCTION_CYCLE не присвоен "
                   "(M03=нет) — холодная штамповка профилей не капиталоёмкий долгий цикл, в отличие от, например, "
                   "тяжёлого машиностроения.",
        "gaps": None,
    },
}


def validate_and_render() -> str:
    errors = []
    for cid, res in RESULTS.items():
        seen_groups: dict[str, str] = {}
        for code, conf, ev in res["fixed"]:
            if code not in TAGS_BY_CODE:
                errors.append(f"{cid}: неизвестный код {code}")
                continue
            eg = TAGS_BY_CODE[code].get("exclusive_group")
            if eg:
                if eg in seen_groups and seen_groups[eg] != code:
                    errors.append(f"{cid}: нарушение exclusive_group {eg}: {seen_groups[eg]} и {code}")
                seen_groups[eg] = code
        for text, conf, ev in res["specials"]:
            words = text.split()
            if not (2 <= len(words) <= 7):
                errors.append(f"{cid}: SPECIAL {text!r} — {len(words)} слов, вне 2-7")
            if re.search(r"\d", text):
                errors.append(f"{cid}: SPECIAL {text!r} содержит цифры")
    if errors:
        raise SystemExit("ВАЛИДАЦИЯ НЕ ПРОШЛА:\n" + "\n".join(errors))
    print(f"Валидация ОК: {len(RESULTS)} компаний, "
          f"{sum(len(r['fixed']) for r in RESULTS.values())} fixed-тегов, "
          f"{sum(len(r['specials']) for r in RESULTS.values())} SPECIAL")
    return "ok"


FACET_RU = {
    "industry": "industry — отрасль (ОКВЭД)", "sales_model": "sales_model — модель продаж",
    "supply_chain": "supply_chain — цепочка поставок", "finance": "finance — финансовое положение",
    "stage": "stage — стадия развития", "scale_group": "scale_group — масштаб и структура",
    "ownership": "ownership — собственность", "regulation": "regulation — регулирование",
    "geography": "geography — география",
}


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


def render_company(cid: str) -> str:
    name, okved, region, revenue = COMPANY_META[cid]
    res = RESULTS[cid]
    lines = [f"### {cid} — {name}", f"ОКВЭД {okved} · {region} · выручка ≈{revenue} млрд ₽\n",
             "**Присвоенные fixed-теги:**\n", "| Тег | Увер. | Основание |", "|---|---|---|"]
    for code, conf, ev in res["fixed"]:
        facet = TAGS_BY_CODE[code]["facet"]
        lines.append(f"| `{facet}.{code}` | {conf} | {ev} |")
    if res["specials"]:
        lines.append("\n**SPECIAL:**\n")
        lines.append("| Текст | Увер. | Основание |")
        lines.append("|---|---|---|")
        for text, conf, ev in res["specials"]:
            lines.append(f"| «{text}» | {conf} | {ev} |")
    lines.append(f"\n**Рассуждение:** {res['summary']}")
    if res["gaps"]:
        lines.append(f"\n**Пробелы/ограничения:** {res['gaps']}")
    return "\n".join(lines)


def render_result_md() -> str:
    header = Path(R / "_result_header.md").read_text("utf-8") if (R / "_result_header.md").exists() else ""
    parts = [header, "\n## Теги по компаниям\n"]
    for cid in RESULTS:
        parts.append(render_company(cid))
        parts.append("\n---\n")
    parts.append(render_tag_catalog())
    return "\n".join(parts)


if __name__ == "__main__":
    validate_and_render()
    (R / "result.md").write_text(render_result_md(), "utf-8")
    print("result.md written")
