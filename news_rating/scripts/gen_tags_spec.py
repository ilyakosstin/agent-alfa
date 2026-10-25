"""Генератор словаря фиксированных тегов по SPEC_tags.md §3.

Словарь закрыт, пишется один раз вручную (здесь — руками команды при подготовке модуля; эмбеддинги
считаются отдельным шагом в tags_spec/build.py, не этим скриптом). Источник правды после генерации —
resources/tags_spec.json.

Правила словаря (SPEC_tags.md §3.3):
  1. Только положительные теги — ни одно описание не содержит отрицаний.
  2. exclusive_group — не больше одного тега компании из группы.
  3. Иерархия — только в facet industry, supply_chain, finance, geography.
  4. Описание — 3-10 слов, понятие, а не формулировка с отрицанием.
"""
from __future__ import annotations

import json
from pathlib import Path

R = Path(__file__).resolve().parents[1] / "resources"

tags: list[dict] = []


def add(facet: str, code: str, parent: str | None, description: str, exclusive_group: str | None = None) -> None:
    n = len(description.split())
    assert 3 <= n <= 10, f"{code}: описание из {n} слов вне 3-10: {description!r}"
    NEG = {"не", "нет", "без", "отсутствие", "кроме", "ни", "неимеющий"}
    assert not (NEG & set(w.strip(",.").lower() for w in description.split())), f"{code}: отрицание в описании"
    tags.append({"code": code, "facet": facet, "parent": parent, "exclusive_group": exclusive_group, "description": description})


# === industry (~40): иерархия по ОКВЭД, верхний уровень — укрупнённые группы ================================
IND = [
    # (code, parent, okved_prefixes, description)
    ("AGRICULTURE", None, ["01", "02", "03"], "сельское и лесное хозяйство, рыболовство"),
    ("MINING", None, ["05", "06", "07", "08"], "добыча полезных ископаемых"),
    ("OIL_GAS", "MINING", ["06"], "добыча нефти и природного газа"),
    ("COAL_MINING", "MINING", ["05"], "добыча каменного и бурого угля"),
    ("METAL_ORE_MINING", "MINING", ["07"], "добыча металлических руд"),
    ("MANUFACTURING", None, ["10", "11", "12", "13", "14", "15", "16", "17", "18", "20", "21", "22", "23", "24", "25", "26", "27", "28", "29", "30", "31", "32", "33"], "обрабатывающее производство товаров"),
    ("FOOD_PRODUCTION", "MANUFACTURING", ["10"], "производство пищевых продуктов"),
    ("BEVERAGES_PRODUCTION", "MANUFACTURING", ["11"], "производство безалкогольных и алкогольных напитков"),
    ("TEXTILE_PRODUCTION", "MANUFACTURING", ["13", "14", "15"], "производство текстиля, одежды, обуви"),
    ("WOOD_PRODUCTS", "MANUFACTURING", ["16"], "производство изделий из дерева"),
    ("PULP_PAPER", "MANUFACTURING", ["17"], "производство бумаги и картона"),
    ("CHEMICALS", "MANUFACTURING", ["20"], "производство химических веществ"),
    ("PHARMA_PRODUCTION", "MANUFACTURING", ["21"], "производство лекарственных средств"),
    ("PLASTICS_RUBBER", "MANUFACTURING", ["22"], "производство резиновых и пластмассовых изделий"),
    ("BUILDING_MATERIALS", "MANUFACTURING", ["23"], "производство строительных материалов"),
    ("METALS", "MANUFACTURING", ["24"], "металлургическое производство стали и сплавов"),
    ("METAL_PRODUCTS", "MANUFACTURING", ["25"], "производство готовых металлических изделий"),
    ("ELECTRONICS_PRODUCTION", "MANUFACTURING", ["26", "27"], "производство электроники и электрооборудования"),
    ("MACHINERY_PRODUCTION", "MANUFACTURING", ["28"], "производство машин и оборудования"),
    ("AUTOMOTIVE_PRODUCTION", "MANUFACTURING", ["29", "30"], "производство транспортных средств"),
    ("FURNITURE_PRODUCTION", "MANUFACTURING", ["31"], "производство мебели для дома и офиса"),
    ("ENERGY_SECTOR", None, ["35"], "производство и распределение электроэнергии"),
    ("WASTE_MANAGEMENT", None, ["36", "37", "38", "39"], "сбор и переработка отходов"),
    ("CONSTRUCTION", None, ["41", "42", "43"], "строительство зданий и сооружений"),
    ("RESIDENTIAL_CONSTRUCTION", "CONSTRUCTION", ["41"], "строительство жилых зданий"),
    ("INFRASTRUCTURE_CONSTRUCTION", "CONSTRUCTION", ["42", "43"], "строительство инженерных сооружений"),
    ("TRADE", None, ["45", "46", "47"], "оптовая и розничная торговля"),
    ("WHOLESALE", "TRADE", ["46"], "оптовая торговля товарами"),
    ("RETAIL", "TRADE", ["47"], "розничная торговля товарами"),
    ("FOOD_RETAIL", "RETAIL", ["47.11", "47.2"], "розничная торговля продуктами питания"),
    ("TRANSPORT", None, ["49", "50", "51"], "грузовые и пассажирские перевозки"),
    ("WAREHOUSING_LOGISTICS", "TRANSPORT", ["52", "53"], "складское хозяйство и логистика"),
    ("HOSPITALITY", None, ["55"], "гостиничная деятельность и размещение"),
    ("FOODSERVICE", None, ["56"], "рестораны и общественное питание"),
    ("IT", None, ["58", "60", "63"], "информационные технологии и медиа"),
    ("TELECOM", "IT", ["61"], "услуги связи и телекоммуникаций"),
    ("SOFTWARE_DEV", "IT", ["62"], "разработка и сопровождение программного обеспечения"),
    ("FINANCE_SECTOR", None, ["64", "65", "66"], "финансовые и страховые услуги"),
    ("REAL_ESTATE", None, ["68"], "операции с недвижимым имуществом"),
    ("PROFESSIONAL_SERVICES", None, ["69", "70", "71", "72", "73", "74", "75"], "консалтинг, инжиниринг и профессиональные услуги"),
    ("HEALTHCARE", None, ["86", "87", "88"], "медицинские и социальные услуги"),
]
for code, parent, okved, desc in IND:
    add("industry", code, parent, desc)
    tags[-1]["okved_prefixes"] = okved

# === sales_model (8): без иерархии =============================================================================
for code, desc in [
    ("B2C", "продажи физическим лицам"),
    ("B2B", "продажи корпоративным клиентам"),
    ("B2G", "продажи государственным заказчикам"),
    ("GOV_CONTRACTS", "исполнение государственных и муниципальных контрактов"),
    ("MARKETPLACE", "продажи через маркетплейсы и агрегаторы"),
    ("TENDERS", "участие в закупочных тендерах"),
    ("DIRECT_SALES", "прямые продажи собственными силами"),
    ("FRANCHISE", "развитие через франшизу"),
]:
    add("sales_model", code, None, desc)

# === supply_chain (10): частичная иерархия ======================================================================
add("supply_chain", "IMPORTER", None, "закупает товары или сырьё за границей")
add("supply_chain", "IMPORT_COMPONENTS", "IMPORTER", "импортирует комплектующие и компоненты")
add("supply_chain", "IMPORT_EQUIPMENT", "IMPORTER", "использует импортное оборудование")
for code, desc in [
    ("EXPORTER", "продаёт товары или услуги за рубеж"),
    ("RAW_MATERIALS_DEPENDENT", "зависит от поставок сырья"),
    ("ENERGY_INTENSIVE", "энергия значимая статья затрат"),
    ("LOGISTICS_DEPENDENT", "зависит от транспортной логистики"),
    ("SINGLE_SUPPLIER_DEPENDENT", "зависит от узкого круга поставщиков"),
    ("LONG_PRODUCTION_CYCLE", "длинный производственный или инвестиционный цикл"),
    ("SEASONAL_DEMAND", "выраженная сезонность спроса"),
]:
    add("supply_chain", code, None, desc)

# === finance (10): иерархия и частичная взаимоисключаемость =====================================================
add("finance", "HAS_DEBT", None, "платит проценты по заёмным средствам")
add("finance", "FLOATING_RATE", "HAS_DEBT", "долг с плавающей процентной ставкой", exclusive_group="debt_rate")
add("finance", "FIXED_RATE_DEBT", "HAS_DEBT", "долг с фиксированной процентной ставкой", exclusive_group="debt_rate")
add("finance", "FX_DEBT", "HAS_DEBT", "долг в иностранной валюте")
add("finance", "LEASING", "HAS_DEBT", "использует лизинг оборудования или техники")
for code, desc in [
    ("FACTORING", "использует факторинг дебиторской задолженности"),
    ("LIQUIDITY_BUFFER", "держит значительный запас ликвидности"),
    ("LOSS_MAKING", "работает с отрицательным финансовым результатом"),
    ("HIGH_LEVERAGE", "высокое отношение долга к прибыли"),
    ("LOW_MARGIN", "низкая рентабельность продаж"),
]:
    add("finance", code, None, desc)

# === stage (4): без иерархии, взаимоисключение ===================================================================
for code, desc in [
    ("STARTUP", "ранняя стадия развития бизнеса"),
    ("GROWTH", "стадия быстрого роста бизнеса"),
    ("MATURE", "стабильный зрелый бизнес"),
    ("DECLINE", "стадия сокращения бизнеса"),
]:
    add("stage", code, None, desc, exclusive_group="stage")

# === scale_group (4): без иерархии ================================================================================
for code, desc in [
    ("GROUP_MEMBER", "входит в группу компаний"),
    ("HOLDING_COMPANY", "управляет несколькими дочерними компаниями"),
    ("LABOR_INTENSIVE", "фонд оплаты труда значимая статья затрат"),
    ("CAPITAL_INTENSIVE", "высокая доля основных средств"),
]:
    add("scale_group", code, None, desc)

# === ownership (3): без иерархии, взаимоисключение =================================================================
for code, desc in [
    ("STATE_OWNED", "государство среди собственников компании"),
    ("FOREIGN_OWNED", "иностранные собственники компании"),
    ("PRIVATE", "частная собственность российских физических лиц"),
]:
    add("ownership", code, None, desc, exclusive_group="ownership")

# === regulation (8): без иерархии ===================================================================================
for code, desc in [
    ("LICENSED", "деятельность требует государственной лицензии"),
    ("MARKING", "продукция подлежит обязательной маркировке"),
    ("REGULATED_PRICES", "цены регулируются государством"),
    ("EXCISE", "продукция облагается акцизом"),
    ("CURRENCY_CONTROL", "операции подпадают под валютный контроль"),
    ("ENVIRONMENTAL_PERMIT", "деятельность требует экологических разрешений"),
    ("SANITARY_CONTROL", "продукция подлежит санитарному надзору"),
    ("EXPORT_CONTROL", "товары подпадают под экспортный контроль"),
]:
    add("regulation", code, None, desc)

# === geography (20): иерархия по регионам и странам ==================================================================
add("geography", "RU", None, "присутствие на всей территории России")
for code, desc in [
    ("RU_CENTRAL", "присутствие в Центральном федеральном округе"),
    ("RU_NORTHWEST", "присутствие в Северо-Западном федеральном округе"),
    ("RU_SOUTH", "присутствие в Южном федеральном округе"),
    ("RU_VOLGA", "присутствие в Приволжском федеральном округе"),
    ("RU_URAL", "присутствие в Уральском федеральном округе"),
    ("RU_SIBERIA", "присутствие в Сибирском федеральном округе"),
    ("RU_FAREAST", "присутствие на Дальнем Востоке России"),
]:
    add("geography", code, "RU", desc)
add("geography", "EAEU", None, "деятельность в странах Евразийского экономического союза")
add("geography", "KZ", "EAEU", "деятельность связана с Казахстаном")
add("geography", "BY", "EAEU", "деятельность связана с Беларусью")
add("geography", "CN", None, "деятельность связана с Китаем")
add("geography", "TR", None, "деятельность связана с Турцией")
add("geography", "IN", None, "деятельность связана с Индией")
add("geography", "US", None, "деятельность связана с США")
add("geography", "EU", None, "деятельность связана со странами Евросоюза")
add("geography", "DE", "EU", "деятельность связана с Германией")
add("geography", "MENA", None, "деятельность на Ближнем Востоке и в Северной Африке")
add("geography", "AE", "MENA", "деятельность связана с Объединёнными Арабскими Эмиратами")
add("geography", "LATAM", None, "деятельность связана со странами Латинской Америки")

FACETS = [
    {"id": "industry", "hierarchy": True, "exclusive": False},
    {"id": "sales_model", "hierarchy": False, "exclusive": False},
    {"id": "supply_chain", "hierarchy": True, "exclusive": False},
    {"id": "finance", "hierarchy": True, "exclusive": "partial"},
    {"id": "stage", "hierarchy": False, "exclusive": True},
    {"id": "scale_group", "hierarchy": False, "exclusive": False},
    {"id": "ownership", "hierarchy": False, "exclusive": True},
    {"id": "regulation", "hierarchy": False, "exclusive": False},
    {"id": "geography", "hierarchy": True, "exclusive": False},
]

if __name__ == "__main__":
    by: dict[str, int] = {}
    for t in tags:
        by[t["facet"]] = by.get(t["facet"], 0) + 1
    print("counts:", by, "| total:", len(tags))
    codes = {t["code"] for t in tags}
    assert len(codes) == len(tags), "дублирующиеся коды тегов"
    for t in tags:
        if t["parent"] is not None:
            assert t["parent"] in codes, f"{t['code']}: родитель {t['parent']} не найден"
            parent = next(p for p in tags if p["code"] == t["parent"])
            assert parent["facet"] == t["facet"], f"{t['code']}: родитель из другого фасета"
    assert 95 <= len(tags) <= 125, f"ожидали ~110 тегов, получили {len(tags)}"
    out = {"version": "1.0", "schema": "tags_spec/1", "spec": "SPEC_tags.md", "facets": FACETS, "tags": tags}
    (R / "tags_spec.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print(f"written resources/tags_spec.json ({len(tags)} тегов)")
