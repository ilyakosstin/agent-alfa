"""Мост «старые теги → SPEC_tags.md» (не часть спецификации — часть интеграции §1: «как теги получены, здесь не определяется»).

news_rating уже получает теги компании из анкеты (resources/questionnaire.json, старый словарь fasetov+деревьев
INDUSTRY/REGION/COUNTRY/COMMODITY/PROPERTY — news_rating/resources/tags.json) и теги сюжета из LLM-анализа
(impact.py, старый формат клауз «И/ИЛИ»). Переписывать анкету и промпт — отдельная большая задача вне объёма
этого внедрения (1600+ строк бизнес-правил). Вместо этого мост переводит уже посчитанные старые теги в входы
нового модуля: часть становится фиксированными тегами словаря SPEC_tags.md, часть — текстами SPECIAL
(обрабатываются через ту же нормализацию/дедуп/вывод тегов §6, что и исходные SPECIAL).

COMMODITY (старый фасет «товар», роль INPUT/OUTPUT) в словарь фиксированных тегов SPEC_tags.md не
переносится как фиксированный тег — в §3.2 такого фасета нет (сопоставимое структурное свойство —
RAW_MATERIALS_DEPENDENT/ENERGY_INTENSIVE в supply_chain). Но терять сигнал «новость про конкретный товар»
нельзя: часть новостей кейса — это прямая аналитика Альфа-Банка по сырью (золото, нефть, газ, зерно,
металлы — Приложение 2). Поэтому COMMODITY.* переводится в текст SPECIAL («зависимость от цен на <товар>»)
и дальше сравнивается через NLI (SPEC §7.2) — это даёт смысловое, а не только структурное сопоставление.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class BridgeAction:
    kind: str          # "fixed" | "special"
    value: str          # код нового тега или текст SPECIAL


# --- PROPERTY.* -> SPEC_tags.md (все 55 id, встречающиеся в questionnaire.json) ------------------------------
PROPERTY_MAP: dict[str, list[BridgeAction]] = {
    "PROPERTY.HAS_DEBT": [BridgeAction("fixed", "HAS_DEBT")],
    "PROPERTY.FLOATING_RATE_DEBT": [BridgeAction("fixed", "FLOATING_RATE")],
    "PROPERTY.FIXED_RATE_DEBT": [BridgeAction("fixed", "FIXED_RATE_DEBT")],
    "PROPERTY.FX_DEBT": [BridgeAction("fixed", "FX_DEBT")],
    "PROPERTY.HIGH_LEVERAGE": [BridgeAction("fixed", "HIGH_LEVERAGE")],
    "PROPERTY.HAS_LEASING": [BridgeAction("fixed", "LEASING")],
    "PROPERTY.HAS_DEPOSITS": [BridgeAction("fixed", "LIQUIDITY_BUFFER")],
    "PROPERTY.USES_FACTORING": [BridgeAction("fixed", "FACTORING")],
    "PROPERTY.LOSS_MAKING": [BridgeAction("fixed", "LOSS_MAKING")],
    "PROPERTY.LOW_MARGIN": [BridgeAction("fixed", "LOW_MARGIN")],
    "PROPERTY.PLANS_BORROWING": [BridgeAction("special", "планы привлечения заёмного финансирования")],
    "PROPERTY.HIGH_CAPEX_PLANNED": [BridgeAction("special", "крупные инвестиции в развитие бизнеса")],

    "PROPERTY.EXPORTER": [BridgeAction("fixed", "EXPORTER")],
    "PROPERTY.REVENUE_IN_FX": [BridgeAction("special", "значительная валютная выручка от экспорта")],
    "PROPERTY.IMPORTER": [BridgeAction("fixed", "IMPORTER")],
    "PROPERTY.IMPORT_GOODS": [BridgeAction("fixed", "IMPORTER"), BridgeAction("special", "импорт готовых потребительских товаров")],
    "PROPERTY.IMPORT_EQUIPMENT": [BridgeAction("fixed", "IMPORT_EQUIPMENT")],
    "PROPERTY.IMPORT_SOFTWARE": [BridgeAction("fixed", "IMPORTER"), BridgeAction("special", "использование иностранного программного обеспечения")],
    "PROPERTY.IMPORT_RAW": [BridgeAction("fixed", "IMPORT_COMPONENTS"), BridgeAction("fixed", "RAW_MATERIALS_DEPENDENT")],
    "PROPERTY.FOREIGN_LINKED": [BridgeAction("fixed", "FOREIGN_OWNED")],
    "PROPERTY.EXPORT_ONE_COUNTRY_DEPENDENT": [BridgeAction("fixed", "EXPORTER"), BridgeAction("special", "высокая зависимость от одной страны экспорта")],

    "PROPERTY.STATE_OWNED": [BridgeAction("fixed", "STATE_OWNED")],
    "PROPERTY.GOV_CONTRACTS": [BridgeAction("fixed", "GOV_CONTRACTS")],
    "PROPERTY.REGULATED_TARIFFS": [BridgeAction("fixed", "REGULATED_PRICES")],
    "PROPERTY.SUBSIDIES": [BridgeAction("special", "получение государственной финансовой поддержки")],
    "PROPERTY.LICENSED_ACTIVITY": [BridgeAction("fixed", "LICENSED")],
    "PROPERTY.SANCTIONS_EXPOSED": [BridgeAction("special", "прямое воздействие международных санкций")],

    "PROPERTY.LABOR_INTENSIVE": [BridgeAction("fixed", "LABOR_INTENSIVE")],
    "PROPERTY.MIGRANT_LABOR": [BridgeAction("special", "труд работников мигрантов по патенту")],
    "PROPERTY.STAFF_SHORTAGE": [BridgeAction("special", "дефицит квалифицированных кадров и специалистов")],
    "PROPERTY.ENERGY_INTENSIVE": [BridgeAction("fixed", "ENERGY_INTENSIVE")],
    "PROPERTY.GAS_INTENSIVE": [BridgeAction("fixed", "ENERGY_INTENSIVE"), BridgeAction("special", "газ основная энергетическая статья затрат")],
    "PROPERTY.ELECTRICITY_INTENSIVE": [BridgeAction("fixed", "ENERGY_INTENSIVE"), BridgeAction("special", "электроэнергия основная энергетическая статья затрат")],
    "PROPERTY.LOGISTICS_HEAVY": [BridgeAction("fixed", "LOGISTICS_DEPENDENT")],
    "PROPERTY.ASSET_HEAVY": [BridgeAction("fixed", "CAPITAL_INTENSIVE")],
    "PROPERTY.SEASONAL": [BridgeAction("fixed", "SEASONAL_DEMAND")],
    "PROPERTY.WEATHER_DEPENDENT": [BridgeAction("special", "зависимость бизнеса от погодных условий")],
    "PROPERTY.HIGH_SUPPLIER_CONCENTRATION": [BridgeAction("fixed", "SINGLE_SUPPLIER_DEPENDENT")],
    "PROPERTY.HIGH_EMISSIONS": [BridgeAction("fixed", "ENVIRONMENTAL_PERMIT")],
    "PROPERTY.AUTOMATION_PLANNED": [BridgeAction("special", "планы автоматизации производственных процессов")],

    "PROPERTY.B2C": [BridgeAction("fixed", "B2C")],
    "PROPERTY.B2C_MASS": [BridgeAction("fixed", "B2C")],
    "PROPERTY.B2C_PREMIUM": [BridgeAction("fixed", "B2C"), BridgeAction("special", "премиальный потребительский сегмент клиентов")],
    "PROPERTY.B2B": [BridgeAction("fixed", "B2B")],
    "PROPERTY.B2G": [BridgeAction("fixed", "B2G")],
    "PROPERTY.MARKETPLACE_SELLER": [BridgeAction("fixed", "MARKETPLACE")],
    "PROPERTY.DELIVERY_AGGREGATOR_SELLER": [BridgeAction("special", "продажи через агрегаторы доставки еды")],
    "PROPERTY.HIGH_CUSTOMER_CONCENTRATION": [BridgeAction("special", "высокая концентрация выручки на клиентах")],
    "PROPERTY.MARKET_LEADER": [BridgeAction("special", "лидирующая позиция на рынке отрасли")],
    "PROPERTY.EXPANDING_REGIONS": [BridgeAction("special", "расширение географии присутствия компании")],
    "PROPERTY.COMPETITOR_ENTRY_RISK": [BridgeAction("special", "усиление конкуренции на рынке")],

    "PROPERTY.STAGE_STARTUP": [BridgeAction("fixed", "STARTUP")],
    "PROPERTY.STAGE_GROWTH": [BridgeAction("fixed", "GROWTH")],
    "PROPERTY.STAGE_MATURE": [BridgeAction("fixed", "MATURE")],
    "PROPERTY.STAGE_DISTRESS": [BridgeAction("fixed", "DECLINE")],

    # SIZE_* сознательно не переносится: масштаб в SPEC_tags.md не тег, а отдельная числовая характеристика
    # (выручка клиента уже есть в данных кейса, REVENUE_COMPANY), дублирование тегом избыточно.
    "PROPERTY.SIZE_SMALL": [],
    "PROPERTY.SIZE_MEDIUM": [],
    "PROPERTY.SIZE_LARGE": [],

    "PROPERTY.NEGATIVE_OWNER_MARK": [BridgeAction("special", "негативные репутационные признаки собственника")],
    "PROPERTY.ESG_REPORTING": [BridgeAction("special", "обязательства по ESG отчётности компании")],
}

# --- REGION.* -> geography (огрублённо до федерального округа) -------------------------------------------------
_REGION_DISTRICT = {
    "REGION.RU": "RU",
    "REGION.CFO": "RU_CENTRAL", "REGION.SZFO": "RU_NORTHWEST", "REGION.YUFO": "RU_SOUTH", "REGION.SKFO": "RU_SOUTH",
    "REGION.PFO": "RU_VOLGA", "REGION.UFO": "RU_URAL", "REGION.SFO": "RU_SIBERIA", "REGION.DFO": "RU_FAREAST",
}
_REGION_PARENT_DISTRICT = {
    "MOSCOW": "RU_CENTRAL", "MO": "RU_CENTRAL", "TULA": "RU_CENTRAL", "KALUGA": "RU_CENTRAL", "RYAZAN": "RU_CENTRAL", "VORONEZH": "RU_CENTRAL",
    "SPB": "RU_NORTHWEST", "LENOBL": "RU_NORTHWEST",
    "KRASNODAR": "RU_SOUTH", "ROSTOV": "RU_SOUTH", "VOLGOGRAD": "RU_SOUTH", "CRIMEA": "RU_SOUTH", "DAGESTAN": "RU_SOUTH",
    "TATARSTAN": "RU_VOLGA", "BASHKORTOSTAN": "RU_VOLGA", "NNOV": "RU_VOLGA", "SAMARA": "RU_VOLGA", "PERM": "RU_VOLGA",
    "SVERDLOVSK": "RU_URAL", "KHMAO": "RU_URAL", "TYUMEN": "RU_URAL", "CHELYABINSK": "RU_URAL",
    "NOVOSIBIRSK": "RU_SIBERIA", "KRASNOYARSK": "RU_SIBERIA", "KEMEROVO": "RU_SIBERIA", "IRKUTSK": "RU_SIBERIA",
    "PRIMORSKY": "RU_FAREAST", "KHABAROVSK": "RU_FAREAST", "SAKHALIN": "RU_FAREAST", "YAKUTIA": "RU_FAREAST",
}

# --- COUNTRY.* -> geography (ближайший узел; у некоторых стран нет отдельного тега — берём макрогруппу) --------
_COUNTRY_MAP = {
    "EAEU": "EAEU", "KZ": "KZ", "BY": "BY", "AM": "EAEU", "KG": "EAEU",
    "CN": "CN", "IN": "IN", "TR": "TR",
    "EU": "EU", "DE": "DE", "IT": "EU", "FR": "EU", "PL": "EU", "ES": "EU",
    "US": "US",
    "MENA": "MENA", "AE": "AE", "SA": "MENA", "IR": "MENA", "EG": "MENA", "DZ": "MENA",
    "LATAM": "LATAM", "BR": "LATAM",
}

# --- COMMODITY.* -> SPECIAL («зависимость от цен на <товар>») ---------------------------------------------------
_COMMODITY_PHRASE = {
    "ENERGY": "зависимость от цен на энергоресурсы", "OIL": "зависимость от цен на нефть",
    "GAS": "зависимость от цен на газ", "COAL": "зависимость от цен на уголь",
    "ELECTRICITY": "зависимость от цен на электроэнергию", "FUEL": "зависимость от цен на моторное топливо",
    "METALS": "зависимость от цен на металлы", "FERROUS": "зависимость от цен на чёрные металлы",
    "NONFERROUS": "зависимость от цен на цветные металлы", "PRECIOUS": "зависимость от цен на драгоценные металлы",
    "AGRI": "зависимость от цен на сельхозпродукцию", "GRAIN": "зависимость от цен на зерно",
    "SUGAR": "зависимость от цен на сахар", "OILSEEDS": "зависимость от цен на масличные культуры",
    "DAIRY_MEAT": "зависимость от молочной и мясной продукции",
    "CHEM": "зависимость от цен на химическое сырьё", "FERTILIZER": "зависимость от цен на удобрения",
    "CHEMICALS": "зависимость от цен на химическое сырьё", "CONSTRUCTION": "зависимость от цен на стройматериалы",
    "BRICK": "зависимость от цен на кирпич", "CEMENT": "зависимость от цен на цемент",
    "TIMBER": "зависимость от цен на лес и пиломатериалы", "ELECTRONICS": "зависимость от цен на электронные компоненты",
    "MEDICAL_EQUIPMENT": "зависимость от цен на медицинское оборудование", "PHARMA": "зависимость от цен на лекарственные средства",
}


def bridge_commodity(old_id: str) -> list[BridgeAction]:
    suffix = old_id.split("COMMODITY.", 1)[1] if old_id.startswith("COMMODITY.") else None
    phrase = _COMMODITY_PHRASE.get(suffix) if suffix else None
    return [BridgeAction("special", phrase)] if phrase else []


# --- INDUSTRY.<okved> -> industry.okved_prefixes (сопоставление по наиболее длинному префиксу ОКВЭД) -----------


def bridge_industry(old_id: str, industry_tags: list[dict]) -> list[BridgeAction]:
    """old_id вида INDUSTRY.<okved-код/секция>; industry_tags — записи facet==industry словаря SPEC_tags.md."""
    okved = old_id.split("INDUSTRY.", 1)[1] if old_id.startswith("INDUSTRY.") else None
    if not okved:
        return []
    best, best_len = None, -1
    for t in industry_tags:
        for pref in t.get("okved_prefixes") or []:
            if okved == pref or okved.startswith(pref + ".") or pref.startswith(okved):
                if len(pref) > best_len:
                    best, best_len = t["code"], len(pref)
    return [BridgeAction("fixed", best)] if best else []


def bridge_region(old_id: str) -> list[BridgeAction]:
    if old_id in _REGION_DISTRICT:
        return [BridgeAction("fixed", _REGION_DISTRICT[old_id])]
    suffix = old_id.split("REGION.", 1)[1] if old_id.startswith("REGION.") else None
    district = _REGION_PARENT_DISTRICT.get(suffix) if suffix else None
    return [BridgeAction("fixed", district)] if district else []


def bridge_country(old_id: str) -> list[BridgeAction]:
    suffix = old_id.split("COUNTRY.", 1)[1] if old_id.startswith("COUNTRY.") else None
    code = _COUNTRY_MAP.get(suffix) if suffix else None
    return [BridgeAction("fixed", code)] if code else []


def bridge_old_tag(old_id: str, industry_tags: list[dict]) -> list[BridgeAction]:
    """Единая точка входа: старый id (любого старого фасета) -> список действий нового модуля."""
    if old_id in PROPERTY_MAP:
        return PROPERTY_MAP[old_id]
    if old_id.startswith("INDUSTRY."):
        return bridge_industry(old_id, industry_tags)
    if old_id.startswith("REGION."):
        return bridge_region(old_id)
    if old_id.startswith("COUNTRY."):
        return bridge_country(old_id)
    if old_id.startswith("COMMODITY."):
        return bridge_commodity(old_id)
    return []


def bridge_company_tags(old_tag_ids: list[str], tagdict) -> tuple[list[str], list[str]]:
    """Старые CompanyTag.tag (без учёта weight/confidence) -> (новые fixed-коды, новые тексты SPECIAL).

    exclusive_group может быть нарушена объединением старых тегов (например, компания указала и STAGE_GROWTH,
    и, по ошибке анкеты, STAGE_MATURE) — на этот случай вызывающий код (profile.py bridge-обёртка) должен
    отфильтровать дубликаты групп перед build_company_profile, иначе ProfileValidationError остановит расчёт
    (SPEC §10: «нарушение exclusive_group — ошибка валидации профиля, R не считается»), что и является
    штатным поведением модуля, а не багом моста.
    """
    industry_tags = [{"code": c, "okved_prefixes": t.okved_prefixes} for c, t in tagdict.by_code.items() if t.facet == "industry"]
    fixed: list[str] = []
    specials: list[str] = []
    for old_id in old_tag_ids:
        for action in bridge_old_tag(old_id, industry_tags):
            if action.kind == "fixed" and action.value not in fixed:
                fixed.append(action.value)
            elif action.kind == "special" and action.value not in specials:
                specials.append(action.value)
    return fixed, specials
