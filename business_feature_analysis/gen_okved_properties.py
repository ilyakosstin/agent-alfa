"""Свойства ОКВЭД-групп для рассуждений агента (задача 5): типичные теги tags_spec, типичное регулирование,
макрофакторы-драйверы. Это ПРИОРЫ — подсказка агенту, что обычно верно для отрасли, а не готовый тег:
агент обязан проверить каждый приор по фактическим данным компании (анкета/таблица), прежде чем его принять
(см. tag_agent.py — приоры передаются с пометкой "typical, verify").

Покрытие: 35 самых частых классов ОКВЭД в данных кейса (~96% компаний, see data/df_Uid_data_hack.csv) —
детально; для остальных классов агент использует properties соответствующего РАЗДЕЛА (окved.json: sections[].description)
как более общий, но всё ещё содержательный приор.

Словарь macro_drivers использует коды news_parser/config/taxonomy.yaml: macro_factors (общий язык с новостным модулем).
"""
from __future__ import annotations

import json
from pathlib import Path

R = Path(__file__).resolve().parent

# (код класса, typical_tags_spec [facet.CODE], regulation [facet.CODE], macro_drivers [taxonomy.yaml коды], note)
PROPS = [
    ("46", ["sales_model.B2B", "supply_chain.LOGISTICS_DEPENDENT"], [],
     ["usd_rub", "cny_rub", "consumer_demand", "credit_market"],
     "Оптовая торговля: посредник между производителем/импортёром и розницей; оборотный капитал, логистика, валютный риск при импортных товарах."),
    ("68", ["sales_model.B2B", "finance.HAS_DEBT"], [],
     ["key_rate", "credit_market"],
     "Операции с недвижимостью: аренда/управление объектами — выручка привязана к ставкам аренды, зависимость от ключевой ставки при заёмном финансировании покупки объектов."),
    ("41", ["supply_chain.LONG_PRODUCTION_CYCLE", "finance.HAS_DEBT", "sales_model.B2C"], ["regulation.LICENSED"],
     ["key_rate", "credit_market", "metals"],
     "Жилищное строительство: проектное финансирование (ставка критична), цены на стройматериалы (металл, цемент), длинный цикл реализации проекта, эскроу-счета."),
    ("56", ["sales_model.B2C", "scale_group.LABOR_INTENSIVE", "supply_chain.SEASONAL_DEMAND"], ["regulation.SANITARY_CONTROL"],
     ["consumer_demand", "labor", "grain_food"],
     "Общественное питание: массовый потребительский спрос, высокая доля ФОТ в затратах, дефицит линейного персонала, рост через агрегаторы доставки."),
    ("71", ["sales_model.B2B"], ["regulation.LICENSED"],
     ["gdp_growth", "key_rate"],
     "Архитектура и инженерные изыскания: объём заказов следует за стройотраслью и промышленными инвестициями; проектные СРО-допуски."),
    ("62", ["sales_model.B2B", "scale_group.LABOR_INTENSIVE", "supply_chain.IMPORTER"], [],
     ["labor", "key_rate"],
     "Разработка ПО: дефицит кадров — главный операционный риск; выручка часто в валюте (экспорт) или от российских заказчиков на фоне импортозамещения."),
    ("45", ["sales_model.B2C", "supply_chain.IMPORTER"], ["regulation.MARKING"],
     ["usd_rub", "key_rate", "consumer_demand"],
     "Торговля автомобилями: сильная зависимость от курса (импортные авто/запчасти), доступности автокредитов, параллельного импорта."),
    ("47", ["sales_model.B2C", "supply_chain.SEASONAL_DEMAND"], ["regulation.MARKING"],
     ["consumer_demand", "usd_rub", "grain_food"],
     "Розничная торговля: прямая зависимость от потребительского спроса и инфляции; маркировка товаров (Честный знак), конкуренция с маркетплейсами."),
    ("70", ["sales_model.B2B"], [],
     ["gdp_growth", "key_rate"],
     "Управленческий консалтинг и головные офисы: спрос следует за деловой активностью и M&A-циклом."),
    ("52", ["sales_model.B2B", "supply_chain.LOGISTICS_DEPENDENT"], [],
     ["usd_rub", "gdp_growth"],
     "Складская логистика: рост вместе с e-commerce, капиталоёмкая инфраструктура (склады), топливные издержки."),
    ("64", ["sales_model.B2B", "sales_model.B2C"], ["regulation.LICENSED", "regulation.CURRENCY_CONTROL"],
     ["key_rate", "credit_market", "ofz_yields"],
     "Финансовые услуги (не банки из выборки, но МФО/лизинговые/финансовые компании): напрямую зависят от ключевой ставки и регулирования ЦБ."),
    ("43", ["supply_chain.LONG_PRODUCTION_CYCLE"], ["regulation.LICENSED"],
     ["key_rate", "metals"],
     "Специализированные строительные работы (субподряд): зависит от общего объёма строительства и цен на материалы."),
    ("49", ["supply_chain.ENERGY_INTENSIVE", "supply_chain.LOGISTICS_DEPENDENT"], ["regulation.LICENSED"],
     ["oil", "gdp_growth"],
     "Сухопутный транспорт и логистика: цены на топливо, тарифы РЖД, грузооборот экономики."),
    ("72", ["sales_model.B2B", "sales_model.GOV_CONTRACTS"], [],
     ["budget"],
     "НИОКР: значимая доля — госфинансирование и гранты, зависимость от бюджетных расходов на науку."),
    ("86", ["sales_model.B2C", "sales_model.GOV_CONTRACTS", "supply_chain.IMPORTER"], ["regulation.LICENSED", "regulation.SANITARY_CONTROL"],
     ["budget", "usd_rub"],
     "Здравоохранение: лицензируемая деятельность, зависимость от госзакупок (ОМС) и импортного оборудования/расходников."),
    ("69", ["sales_model.B2B"], ["regulation.LICENSED"],
     ["gdp_growth"],
     "Юридические и бухгалтерские услуги: спрос следует за деловой активностью и регуляторными изменениями (больше изменений — больше спроса на консультации)."),
    ("73", ["sales_model.B2B"], [],
     ["consumer_demand", "gdp_growth"],
     "Реклама и маркетинг: рекламные бюджеты бизнеса — одна из первых статей сокращения при спаде деловой активности."),
    ("55", ["sales_model.B2C", "supply_chain.SEASONAL_DEMAND"], ["regulation.LICENSED"],
     ["consumer_demand"],
     "Гостиницы: туристический поток, сезонность, чувствительность к геополитике (въездной туризм)."),
    ("25", ["supply_chain.RAW_MATERIALS_DEPENDENT", "scale_group.CAPITAL_INTENSIVE"], [],
     ["metals", "gdp_growth"],
     "Производство металлоизделий: цены на металлопрокат как основное сырьё, спрос со стороны стройки и промышленности."),
    ("63", ["sales_model.B2B"], [],
     ["labor"],
     "ИТ-услуги (кроме разработки): дефицит кадров, спрос на импортозамещение инфраструктуры."),
    ("93", ["sales_model.B2C"], ["regulation.LICENSED"],
     ["consumer_demand"],
     "Спорт и развлечения: зависит от располагаемых доходов населения."),
    ("82", ["sales_model.B2B"], [],
     ["labor", "gdp_growth"],
     "Бизнес-услуги (аутсорсинг, админ. поддержка): следует за общей деловой активностью."),
    ("77", ["finance.LEASING", "sales_model.B2B"], [],
     ["key_rate"],
     "Аренда и лизинг: прямая зависимость от ключевой ставки (стоимость фондирования) и инвестиционной активности арендаторов."),
    ("42", ["sales_model.GOV_CONTRACTS", "supply_chain.LONG_PRODUCTION_CYCLE"], ["regulation.LICENSED"],
     ["budget", "metals"],
     "Строительство инженерных сооружений (дороги, инфраструктура): преимущественно госзаказ, бюджетное финансирование."),
    ("80", ["sales_model.B2B"], ["regulation.LICENSED"],
     ["gdp_growth"],
     "Охранная деятельность: лицензируемая, спрос со стороны бизнеса и недвижимости."),
    ("33", ["sales_model.B2B"], [],
     ["metals", "gdp_growth"],
     "Ремонт и монтаж промышленного оборудования: зависит от инвестиционной активности промышленных заказчиков."),
    ("10", ["supply_chain.RAW_MATERIALS_DEPENDENT", "sales_model.B2C"], ["regulation.MARKING", "regulation.SANITARY_CONTROL"],
     ["grain_food", "consumer_demand"],
     "Пищевая промышленность: цены на сельхозсырьё, маркировка (Честный знак), санитарный контроль, потребительский спрос."),
    ("23", ["supply_chain.ENERGY_INTENSIVE", "scale_group.CAPITAL_INTENSIVE"], ["regulation.ENVIRONMENTAL_PERMIT"],
     ["metals", "key_rate"],
     "Стройматериалы (кирпич, цемент, бетон): энергоёмкое производство, экологические разрешения на выбросы, спрос со стороны стройки."),
    ("96", ["sales_model.B2C"], ["regulation.LICENSED"],
     ["consumer_demand"],
     "Персональные услуги: локальный потребительский спрос."),
    ("07", ["supply_chain.EXPORTER", "scale_group.CAPITAL_INTENSIVE"], ["regulation.EXPORT_CONTROL", "regulation.ENVIRONMENTAL_PERMIT"],
     ["metals", "usd_rub"],
     "Добыча металлических руд: мировые цены на металлы, экспортные пошлины, курс рубля."),
    ("60", ["sales_model.B2C"], ["regulation.LICENSED"],
     ["consumer_demand"],
     "Теле/радиовещание: рекламный рынок, регулирование контента."),
    ("59", ["sales_model.B2C"], [],
     ["consumer_demand"],
     "Производство видео/кино/ТВ-контента: рекламный и подписочный рынок, господдержка контента."),
    ("22", ["supply_chain.RAW_MATERIALS_DEPENDENT"], [],
     ["usd_rub"],
     "Резиновые и пластмассовые изделия: сырьё — продукты нефтехимии, курс валют."),
    ("81", ["sales_model.B2B", "scale_group.LABOR_INTENSIVE"], [],
     ["labor"],
     "Обслуживание зданий и территорий (клининг, благоустройство): трудоёмкий бизнес, низкая маржа."),
    ("79", ["sales_model.B2C"], ["regulation.LICENSED"],
     ["usd_rub", "consumer_demand"],
     "Туроператоры: курс валют, геополитика (доступность направлений), располагаемые доходы населения."),
    ("38", ["regulation.ENVIRONMENTAL_PERMIT"], ["regulation.ENVIRONMENTAL_PERMIT"],
     ["budget"],
     "Переработка отходов: экологическое регулирование, растущий спрос (экологическая повестка), часто регулируемые тарифы/госконтракты."),
    ("35", ["regulation.REGULATED_PRICES", "scale_group.CAPITAL_INTENSIVE"], ["regulation.REGULATED_PRICES"],
     ["gas", "key_rate"],
     "Энергетика: регулируемые тарифы, капиталоёмкая инфраструктура, цены на топливо для генерации."),
]


VALID_MACRO_DRIVERS = {"key_rate", "inflation", "usd_rub", "cny_rub", "oil", "gas", "metals", "gold", "grain_food",
                       "gdp_growth", "consumer_demand", "labor", "budget", "ofz_yields", "credit_market"}


def main() -> None:
    okved = json.loads((R / "okved.json").read_text("utf-8"))
    div_by_code = {d["code"]: d for d in okved["divisions"]}
    tags_spec_codes = {t["code"] for t in json.loads((R.parent / "news_rating/resources/tags_spec.json").read_text("utf-8"))["tags"]}
    entries = []
    seen = set()
    for code, tags, reg, drivers, note in PROPS:
        assert code not in seen, f"{code}: дубликат"
        seen.add(code)
        assert code in div_by_code, f"{code}: нет в okved.json divisions"
        for t in tags + reg:
            facet, _, bare = t.partition(".")
            assert bare in tags_spec_codes, f"{code}: неизвестный тег tags_spec {t!r}"
        for d in drivers:
            assert d in VALID_MACRO_DRIVERS, f"{code}: неизвестный macro_driver {d!r}"
        entries.append({"code": code, "section": div_by_code[code]["section"], "typical_tags_spec": tags,
                        "typical_regulation": reg, "macro_drivers": drivers, "note": note})
    out = {
        "note": "Приоры по классам ОКВЭД — подсказка агенту, что ОБЫЧНО верно для отрасли; каждый тег должен быть "
                "подтверждён фактическими данными компании (анкета/таблица), прежде чем агент его присвоит. "
                "Для классов, не перечисленных здесь, использовать properties соответствующего раздела (okved.json).",
        "coverage": f"{len(PROPS)} классов ОКВЭД (самые частые в data/df_Uid_data_hack.csv, ~96% компаний)",
        "divisions": entries,
    }
    (R / "okved_properties.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print(f"written okved_properties.json: {len(entries)} классов")


if __name__ == "__main__":
    main()
