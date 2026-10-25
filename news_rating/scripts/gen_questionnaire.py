"""Анкета (placeholder): 12 основных вопросов + уточняющие + 1 свободный. Источник правды после генерации — resources/questionnaire.json.
Уровни в dependency — уровни шкалы dependency_level (0..4)."""
import json
from pathlib import Path

R = Path(__file__).resolve().parents[1] / "resources"
P = lambda n, w=1.0, **kw: {"tag": f"PROPERTY.{n}", "weight": w, **kw}


def opt(value, label, tags=(), dep=None, rules=None):
    o = {"value": value, "label": label, "tags": list(tags), "dependency": dep or {}}
    if rules is not None:
        o["rules"] = rules
    return o


def rule(min_share, tags=(), dep=None):
    return {"min_share": min_share, "tags": list(tags), "dependency": dep or {}}


Q = []


def q(id, block, tier, required, type, text, **kw):
    Q.append({"id": id, "block": block, "tier": tier, "required": required, "type": type, "text": text, **kw})


# --- деятельность ---------------------------------------------------------------------------------------
q("Q01", "activity", "core", True, "tags", "Чем занимается компания? Выберите до 3 направлений и укажите долю выручки каждого.",
  facets=["INDUSTRY"], max_choices=3, with_share=True, help="Отрасль определяет отраслевой приор зависимости от факторов.",
  prefill={"dataset_field": "MAINOKVED_CODE"})
q("Q02", "activity", "core", True, "shares", "Кто ваши клиенты? Распределите 100% выручки.",
  options=[
      opt("b2c_mass", "Население, массовый сегмент", rules=[rule(30, [P("B2C_MASS", "share"), P("B2C", 1.0)], {"ECON.CONSUMER_DEMAND": 3, "SOC.CONSUMER_TRENDS": 2}),
                                                           rule(10, [P("B2C_MASS", "share")], {"ECON.CONSUMER_DEMAND": 2})]),
      opt("b2c_premium", "Население, премиальный сегмент", rules=[rule(20, [P("B2C_PREMIUM", "share"), P("B2C", 1.0)], {"ECON.CONSUMER_DEMAND": 3}), rule(5, [P("B2C_PREMIUM", "share")], {"ECON.CONSUMER_DEMAND": 2})]),
      opt("b2b", "Другие компании", rules=[rule(50, [P("B2B", "share")], {"ECON.ACTIVITY": 3}), rule(10, [P("B2B", "share")], {"ECON.ACTIVITY": 2})]),
      opt("b2g", "Государство и госкомпании", rules=[rule(50, [P("B2G", "share"), P("GOV_CONTRACTS")], {"ECON.GOV_SPENDING": 4, "LEG.PUBLIC_PROCUREMENT": 3, "POL.STATE_SUPPORT": 2}),
                                                  rule(20, [P("B2G", "share"), P("GOV_CONTRACTS")], {"ECON.GOV_SPENDING": 3, "LEG.PUBLIC_PROCUREMENT": 2}),
                                                  rule(5, [P("B2G", "share")], {"ECON.GOV_SPENDING": 2})])])
q("Q03", "geography", "core", True, "tags", "В каких регионах находятся производство и ключевые активы?", facets=["REGION"], max_choices=6,
  base_dependency={"POL.REGIONAL_AUTHORITIES": 2}, prefill={"dataset_field": "REGION"})
q("Q04", "geography", "extra", False, "tags", "В каких регионах вы продаёте? Выберите «Россия», если по всей стране.", facets=["REGION"], max_choices=8)
# --- внешняя торговля -----------------------------------------------------------------------------------
q("Q05", "trade", "core", True, "single", "Какая доля выручки приходится на экспорт?",
  options=[opt("none", "Экспорта нет"),
           opt("lt10", "Менее 10%", [P("EXPORTER", 0.5)], {"ECON.FX_USD_EUR": 2, "POL.TRADE_POLICY": 2}),
           opt("10_40", "10–40%", [P("EXPORTER"), P("REVENUE_IN_FX")], {"ECON.FX_USD_EUR": 3, "ECON.FX_CNY": 2, "POL.TRADE_POLICY": 3, "POL.SANCTIONS": 2, "LEG.CURRENCY_CONTROL": 2, "ECON.LOGISTICS": 3, "POL.GEOPOLITICS": 2}),
           opt("gt40", "Более 40%", [P("EXPORTER"), P("REVENUE_IN_FX")], {"ECON.FX_USD_EUR": 4, "ECON.FX_CNY": 2, "POL.TRADE_POLICY": 4, "POL.SANCTIONS": 3, "LEG.CURRENCY_CONTROL": 3, "ECON.LOGISTICS": 3, "POL.GEOPOLITICS": 3})],
  prefill={"dataset_field": "FTS_FLAG"})
q("Q06", "trade", "extra", False, "tags", "В какие страны вы экспортируете? Отметьте основные.", facets=["COUNTRY"], max_choices=6,
  tag_rules={"COUNTRY.CN": {"*": {"tags": [], "dependency": {"ECON.FX_CNY": 3}}}, "COUNTRY.EU": {"*": {"tags": [], "dependency": {"POL.SANCTIONS": 3}}},
             "COUNTRY.US": {"*": {"tags": [], "dependency": {"POL.SANCTIONS": 3}}}, "COUNTRY.TR": {"*": {"tags": [], "dependency": {"POL.TRADE_POLICY": 3}}},
             "COUNTRY.MENA": {"*": {"tags": [], "dependency": {"POL.GEOPOLITICS": 3}}}})
q("Q07", "trade", "core", True, "single", "Какая доля затрат приходится на импорт (сырьё, товары, оборудование, ПО)?",
  options=[opt("none", "Импорта нет"),
           opt("lt10", "Менее 10%", [P("IMPORTER", 0.5)], {"ECON.FX_USD_EUR": 2, "POL.TRADE_POLICY": 2}),
           opt("10_30", "10–30%", [P("IMPORTER")], {"ECON.FX_USD_EUR": 3, "POL.TRADE_POLICY": 3, "POL.SANCTIONS": 2, "LEG.CURRENCY_CONTROL": 2, "ECON.SUPPLY_CHAIN": 3, "ECON.LOGISTICS": 2}),
           opt("gt30", "Более 30%", [P("IMPORTER")], {"ECON.FX_USD_EUR": 4, "POL.TRADE_POLICY": 4, "POL.SANCTIONS": 3, "LEG.CURRENCY_CONTROL": 3, "ECON.SUPPLY_CHAIN": 3, "ECON.LOGISTICS": 3, "POL.LOCALIZATION": 2})])
q("Q08", "trade", "extra", False, "multi", "Что именно вы импортируете?",
  options=[opt("goods", "Готовые товары", [P("IMPORT_GOODS")], {"ECON.SUPPLY_CHAIN": 2}),
           opt("equipment", "Оборудование", [P("IMPORT_EQUIPMENT")], {"TECH.IMPORT_ACCESS": 3}),
           opt("software", "ПО, облака, базы данных", [P("IMPORT_SOFTWARE")], {"TECH.IMPORT_ACCESS": 3, "TECH.CYBER": 1}),
           opt("raw", "Сырьё и комплектующие", [P("IMPORT_RAW")], {"ECON.SUPPLY_CHAIN": 3, "ECON.LOGISTICS": 2})])
q("Q09", "trade", "extra", False, "tags", "Из каких стран вы импортируете?", facets=["COUNTRY"], max_choices=6,
  tag_rules={"COUNTRY.CN": {"*": {"tags": [], "dependency": {"ECON.FX_CNY": 3}}}, "COUNTRY.EU": {"*": {"tags": [], "dependency": {"POL.SANCTIONS": 3, "ECON.FX_USD_EUR": 3}}}})
# --- затраты --------------------------------------------------------------------------------------------
q("Q10", "costs", "core", True, "shares", "Из чего состоят затраты? Распределите 100%.",
  options=[
      opt("raw", "Сырьё и материалы", rules=[rule(25, [], {"ECON.SUPPLY_CHAIN": 2}), rule(10, [], {"ECON.SUPPLY_CHAIN": 1})]),
      opt("energy", "Энергия (электричество, газ, топливо)", rules=[rule(15, [P("ENERGY_INTENSIVE")], {"ECON.ENERGY_TARIFFS": 3}), rule(5, [], {"ECON.ENERGY_TARIFFS": 2})]),
      opt("staff", "Персонал", rules=[rule(40, [P("LABOR_INTENSIVE")], {"SOC.LABOR_MARKET": 4}), rule(25, [P("LABOR_INTENSIVE")], {"SOC.LABOR_MARKET": 3}), rule(10, [], {"SOC.LABOR_MARKET": 2})]),
      opt("logistics", "Логистика", rules=[rule(15, [P("LOGISTICS_HEAVY")], {"ECON.LOGISTICS": 3}), rule(5, [], {"ECON.LOGISTICS": 2})]),
      opt("rent", "Аренда", rules=[rule(20, [], {"ECON.REAL_ESTATE": 3}), rule(8, [], {"ECON.REAL_ESTATE": 2})]),
      opt("financing", "Обслуживание кредитов", rules=[rule(10, [], {"ECON.KEY_RATE": 3, "ECON.CREDIT_MARKET": 2})]),
      opt("other", "Прочее")])
q("Q11", "costs", "core", True, "tags", "Какое сырьё или товар для вас ключевые? Отметьте роль: покупаете (сырьё) или продаёте (ваш товар).",
  facets=["COMMODITY"], max_choices=6, with_role=True,
  tag_rules={
      "COMMODITY.OIL": {"INPUT": {"tags": [], "dependency": {"ECON.OIL_FUEL": 3}}, "OUTPUT": {"tags": [], "dependency": {"ECON.OIL_FUEL": 4, "POL.SANCTIONS": 3}}},
      "COMMODITY.FUEL": {"INPUT": {"tags": [], "dependency": {"ECON.OIL_FUEL": 3, "ECON.LOGISTICS": 2}}},
      "COMMODITY.GAS": {"INPUT": {"tags": [P("GAS_INTENSIVE")], "dependency": {"ECON.GAS": 4}}, "OUTPUT": {"tags": [], "dependency": {"ECON.GAS": 4}}},
      "COMMODITY.COAL": {"*": {"tags": [], "dependency": {"ECON.ENERGY_TARIFFS": 3}}},
      "COMMODITY.ELECTRICITY": {"INPUT": {"tags": [P("ELECTRICITY_INTENSIVE")], "dependency": {"ECON.ENERGY_TARIFFS": 4}}},
      "COMMODITY.METALS": {"*": {"tags": [], "dependency": {"ECON.METALS": 3}}},
      "COMMODITY.AGRI": {"INPUT": {"tags": [], "dependency": {"ECON.AGRI_PRICES": 3}}, "OUTPUT": {"tags": [], "dependency": {"ECON.AGRI_PRICES": 4, "POL.TRADE_POLICY": 3, "ENV.WEATHER_CLIMATE": 3}}},
      "COMMODITY.CHEM": {"INPUT": {"tags": [], "dependency": {"ECON.FERTILIZERS_CHEM": 3}}},
      "COMMODITY.FERTILIZER": {"INPUT": {"tags": [], "dependency": {"ECON.FERTILIZERS_CHEM": 3}}, "OUTPUT": {"tags": [], "dependency": {"ECON.FERTILIZERS_CHEM": 4, "POL.TRADE_POLICY": 3}}},
      "COMMODITY.CONSTRUCTION": {"*": {"tags": [], "dependency": {"ECON.REAL_ESTATE": 3}}},
      "COMMODITY.TIMBER": {"*": {"tags": [], "dependency": {"ECON.SUPPLY_CHAIN": 2}}},
      "COMMODITY.ELECTRONICS": {"INPUT": {"tags": [], "dependency": {"TECH.IMPORT_ACCESS": 3, "ECON.SUPPLY_CHAIN": 3}}},
      "COMMODITY.MEDICAL_EQUIPMENT": {"*": {"tags": [], "dependency": {"LEG.INDUSTRY_REGULATION": 3, "ECON.GOV_SPENDING": 2}}},
      "COMMODITY.PHARMA": {"*": {"tags": [], "dependency": {"LEG.INDUSTRY_REGULATION": 3, "POL.LOCALIZATION": 2}}}})
# --- финансы --------------------------------------------------------------------------------------------
q("Q12", "finance", "core", True, "single", "Есть ли у компании кредиты или займы и какая у них ставка?",
  options=[opt("none", "Нет кредитов и займов"),
           opt("fixed", "Да, ставка фиксированная", [P("HAS_DEBT"), P("FIXED_RATE_DEBT")], {"ECON.KEY_RATE": 1, "ECON.CREDIT_MARKET": 2}),
           opt("floating", "Да, плавающая ставка", [P("HAS_DEBT"), P("FLOATING_RATE_DEBT")], {"ECON.KEY_RATE": 3, "ECON.CREDIT_MARKET": 2, "ECON.INFLATION": 1})],
  prefill={"dataset_field": "CL_PRODUCT_LOA_MARK"})
q("Q13", "finance", "extra", False, "single", "Чему равно отношение долга к EBITDA?",
  options=[opt("na", "Нет долга / не знаю"), opt("lt1", "Меньше 1"), opt("1_3", "От 1 до 3", dep={"ECON.KEY_RATE": 3}),
           opt("gt3", "Больше 3", [P("HIGH_LEVERAGE")], {"ECON.KEY_RATE": 4, "ECON.CREDIT_MARKET": 3})])
q("Q14", "finance", "extra", False, "multi", "Что ещё есть из финансовых инструментов?",
  options=[opt("fx_debt", "Валютный долг или расчёты в валюте", [P("FX_DEBT")], {"ECON.FX_USD_EUR": 3}),
           opt("leasing", "Лизинг", [P("HAS_LEASING")], {"ECON.KEY_RATE": 2}),
           opt("deposits", "Крупные депозиты", [P("HAS_DEPOSITS")], {"ECON.KEY_RATE": 2}),
           opt("factoring", "Факторинг или длинная дебиторка", [P("USES_FACTORING")], {"ECON.CREDIT_MARKET": 2})],
  prefill={"dataset_field": "CL_PRODUCT_LEA_MARK"})
q("Q15", "plans", "core", True, "multi", "Что планируется в ближайшие 12 месяцев?",
  options=[opt("borrowing", "Новое заимствование", [P("PLANS_BORROWING")], {"ECON.KEY_RATE": 3, "ECON.CREDIT_MARKET": 3}),
           opt("capex", "Расширение мощностей, крупные инвестиции", [P("HIGH_CAPEX_PLANNED")], {"ECON.ACTIVITY": 2, "ECON.KEY_RATE": 2}),
           opt("new_regions", "Выход в новые регионы или страны", [P("EXPANDING_REGIONS")], {"ECON.REAL_ESTATE": 2, "ECON.COMPETITION": 2, "POL.REGIONAL_AUTHORITIES": 2}),
           opt("mna", "Сделки M&A", dep={"ECON.COMPETITION": 2, "LEG.ANTITRUST_PRICES": 2}),
           opt("cuts", "Сокращение", dep={"SOC.LABOR_MARKET": 1}),
           opt("new_suppliers", "Смена поставщиков", dep={"ECON.SUPPLY_CHAIN": 3}),
           opt("automation", "Автоматизация", [P("AUTOMATION_PLANNED")], {"TECH.INDUSTRY_SHIFT": 2, "TECH.DIGITAL_AI": 2}),
           opt("none", "Особых планов нет")])
# --- персонал, регулирование ----------------------------------------------------------------------------
q("Q16", "staff", "extra", False, "single", "Какая доля сотрудников — мигранты по патенту?",
  options=[opt("none", "Нет"), opt("lt10", "До 10%", [P("MIGRANT_LABOR", 0.5)], {"LEG.LABOR_MIGRATION": 2}),
           opt("10_30", "10–30%", [P("MIGRANT_LABOR")], {"LEG.LABOR_MIGRATION": 3, "SOC.LABOR_MARKET": 3}),
           opt("gt30", "Более 30%", [P("MIGRANT_LABOR")], {"LEG.LABOR_MIGRATION": 4, "SOC.LABOR_MARKET": 3})])
q("Q17", "staff", "extra", False, "single", "Есть ли дефицит ключевых специалистов?",
  options=[opt("no", "Нет"), opt("yes", "Да", [P("STAFF_SHORTAGE")], {"SOC.LABOR_MARKET": 3})])
q("Q18", "regulation", "core", True, "multi", "Что относится к вашей компании?",
  options=[opt("licensed", "Лицензируемая деятельность или обязательная регистрация продукции", [P("LICENSED_ACTIVITY")], {"LEG.INDUSTRY_REGULATION": 4}),
           opt("regulated_tariffs", "Цены или тарифы регулирует государство", [P("REGULATED_TARIFFS")], {"LEG.ANTITRUST_PRICES": 3}),
           opt("subsidies", "Получаем господдержку (субсидии, льготные кредиты)", [P("SUBSIDIES")], {"POL.STATE_SUPPORT": 3}),
           opt("state_owned", "Есть государственные собственники", [P("STATE_OWNED")], {"POL.STATE_SUPPORT": 2, "ECON.GOV_SPENDING": 2}),
           opt("sanctions", "Нас прямо затрагивают санкции и экспортные ограничения", [P("SANCTIONS_EXPOSED")], {"POL.SANCTIONS": 4}),
           opt("emissions", "Производство с заметными выбросами", [P("HIGH_EMISSIONS")], {"ENV.ECO_REGULATION": 3}),
           opt("digital", "Критичны IT-системы или персональные данные клиентов", dep={"LEG.DATA_IT": 3, "TECH.CYBER": 3, "TECH.DIGITAL_AI": 2}),
           opt("none", "Ничего из перечисленного")])
# --- масштаб, стадия, рынок -----------------------------------------------------------------------------
q("Q19", "scale", "core", True, "single", "Какая годовая выручка компании?",
  options=[opt("lt1", "До 1 млрд ₽", [P("SIZE_SMALL")]), opt("1_15", "1–15 млрд ₽", [P("SIZE_MEDIUM")]), opt("gt15", "Более 15 млрд ₽", [P("SIZE_LARGE")])],
  prefill={"dataset_field": "REVENUE_COMPANY"})
q("Q20", "scale", "core", True, "single", "На какой стадии бизнес?",
  options=[opt("startup", "Старт", [P("STAGE_STARTUP")]), opt("growth", "Быстрый рост", [P("STAGE_GROWTH")]), opt("mature", "Зрелый, стабильный", [P("STAGE_MATURE")]),
           opt("distress", "Кризис, финансовые трудности", [P("STAGE_DISTRESS"), P("LOSS_MAKING")], {"ECON.CREDIT_MARKET": 3, "ECON.KEY_RATE": 3})])
q("Q21", "scale", "extra", False, "single", "Какая рентабельность?",
  options=[opt("loss", "Убыток", [P("LOSS_MAKING")], {"ECON.INFLATION": 2}), opt("0_5", "0–5%", [P("LOW_MARGIN")], {"ECON.INFLATION": 2}),
           opt("5_15", "5–15%"), opt("gt15", "Более 15%")])
q("Q22", "market", "extra", False, "multi", "Есть ли у бизнеса сезонность или зависимость от погоды?",
  options=[opt("seasonal", "Выраженная сезонность", [P("SEASONAL")], {"ENV.WEATHER_CLIMATE": 2}),
           opt("weather", "Результат зависит от погоды и урожая", [P("WEATHER_DEPENDENT")], {"ENV.WEATHER_CLIMATE": 4}), opt("none", "Нет")])
q("Q23", "market", "extra", False, "multi", "Что верно про рынок и каналы продаж?",
  options=[opt("marketplace", "Заметная доля продаж через маркетплейсы", [P("MARKETPLACE_SELLER")], {"LEG.DATA_IT": 2}),
           opt("aggregators", "Заметная доля продаж через агрегаторы доставки", [P("DELIVERY_AGGREGATOR_SELLER")], {"LEG.DATA_IT": 2}),
           opt("customer_conc", "Топ-3 клиента дают более 30% выручки", [P("HIGH_CUSTOMER_CONCENTRATION")], {"ECON.COMPETITION": 2}),
           opt("supplier_conc", "1–3 поставщика критичны", [P("HIGH_SUPPLIER_CONCENTRATION")], {"ECON.SUPPLY_CHAIN": 3}),
           opt("leader", "Мы лидер или в топ-5 рынка", [P("MARKET_LEADER")], {"ECON.COMPETITION": 2}),
           opt("entry", "Ждём выхода новых конкурентов", [P("COMPETITOR_ENTRY_RISK")], {"ECON.COMPETITION": 4})])
q("Q24", "free", "core", False, "text", "Что ещё важно знать о вашем бизнесе: особенности, планы, главные внешние риски? (до 500 знаков)",
  max_chars=500, help="Из этого ответа ИИ выделяет до 3 особенностей (SPECIAL), которые не выражаются стандартными тегами.")

doc = {"version": "0.1-placeholder", "schema": "questionnaire/1", "tiers": {"core": "основные", "extra": "уточняющие"}, "questions": Q}
(R / "questionnaire.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", "utf-8")
print(len(Q), sum(1 for x in Q if x["tier"] == "core"), sum(1 for x in Q if x["required"]))

scoring = {
    "version": "1", "schema": "scoring/1",
    "factor_channel": {"pair": "geometric", "aggregation": "decay_nor", "beta": 0.5, "category_sens_cap": 0.5, "max_factors_per_story": 6},
    "tag_channel": {"idf": "smoothed", "idf_min_companies": 10, "role_mismatch_factor": 0.5, "property_only_clause_factor": 0.5,
                    "special": {"mode": "embedding", "weight": 0.5, "description_factor": 0.7, "embedder": "hash",
                                "thresholds": {"hash": {"lo": 0.15, "hi": 0.29}, "local:multilingual-e5-small": {"lo": 0.80, "hi": 0.88},
                                               "api": {"lo": 0.75, "hi": 0.85}}}},
    "insight_channel": {"candidate_min_tag_rel": 0.5, "max_candidates": 5, "pre_factor": 0.5, "aggregation": "decay_nor", "beta": 0.5},
    "channels": {"w_factor": 1.0, "w_insight": 0.7, "w_tag": 0.4},
    "thresholds": {"t_pre": 0.40, "t_floor": 0.65, "t_crit": 0.85},
    "stories": {"window_hours": 72, "candidate_weights": {"embedding": 0.5, "entities": 0.3, "event_type": 0.2},
                "candidate_min": 0.30, "auto_join_min": 0.88, "join_min_level": 2, "max_llm_candidates": 3,
                "resynth_min_new_facts": 1, "close_after_hours": 168, "representatives": 2},
    "freshness": {"half_life_hours": {"operative": 48, "tactical": 168, "strategic": 504}, "default_horizon": "tactical"},
    "llm": {"roles": {"story_card": "fast", "story_impact": "strong", "company_sens": "strong", "pair_analysis": "strong",
                      "pair_analysis_batch": "strong", "story_match": "fast", "special_extract": "fast"},
            "daily_budget_rub": 40, "max_workers": 6, "pair_batch_size": 5},
}
(R / "scoring.json").write_text(json.dumps(scoring, ensure_ascii=False, indent=2) + "\n", "utf-8")
