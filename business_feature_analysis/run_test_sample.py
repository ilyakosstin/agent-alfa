"""Тестовая выборка (задача 7 в постановке пользователя): формирует контекст для N компаний (реальная строка
таблицы + графовые признаки + придуманные, но правдоподобные ответы формы) — именно то, что получил бы
tag_agent.assign_tags(). Здесь используется для ручной прогонки (нет ключа LLM кейса в этой сессии, см.
result.md "Как это было посчитано"), но код идентичен тому, что использует реальный агент.
"""
from __future__ import annotations

import json
from pathlib import Path

from graph_features import company_graph_profile
from kb_search import EconomicKB
from tag_agent import build_context, load_company_row, okved_section_of, DEFAULT_DATASET_DIR

# (company_id, ветка формы — для справки, ответы формы (id вопроса -> значение/список), 1-2 поисковых запроса в RAG)
COMPANIES: list[tuple[str, str, dict, list[str]]] = [
    ("U_1595", "trade", {
        "C01": ["b2c"], "C02": "floating", "C03": "yes", "C04": "1_3", "C05": "mid", "C06": "15_25", "C07": "lt30",
        "C08": "no", "C11": ["seasonal"], "C12": "Коллекции сезонные, закупки за полгода до продаж",
        "T01": "gt50", "T02": "yes", "T03": "no",
    }, ["импортная одежда курс валют", "розничная торговля сезонность"]),

    ("U_44792", "it_services", {
        "C01": ["b2b"], "C05": "high", "C06": "gt25", "C08": "no",
        "C12": "Выручка в основном от крупных корпоративных заказчиков в России",
        "I01": "yes", "I02": "yes", "I03": "no",
    }, ["дефицит ИТ специалистов", "импортозамещение программного обеспечения"]),

    ("U_68157", "construction", {
        "C01": ["b2c", "b2b"], "C02": "floating", "C03": "no", "C04": "1_3", "C05": "mid", "C06": "15_25", "C07": "gt30",
        "C08": "no", "C09": "mature", "C10": "no",
        "C12": "Строим жилые комплексы и коммерческую недвижимость по проектному финансированию",
        "F01": "yes", "F02": "yes", "F03": "yes",
    }, ["ключевая ставка проектное финансирование застройщик", "цены на металл стройматериалы"]),

    ("U_3642", "finance_realestate", {
        "C01": ["b2b", "b2c"], "C05": "high", "C08": "yes", "C09": "mature", "C10": "yes",
        "C12": "Управляем портфелем коммерческой недвижимости в Москве, сдаём в аренду",
        "K01": "yes", "K02": "no", "K03": "no",
    }, ["коммерческая недвижимость ставка аренды", "концентрация одного арендатора риск"]),

    ("U_3263", "transport_logistics", {
        "C01": ["b2b"], "C05": "low", "C06": "gt25", "C08": "no", "C09": "mature", "C11": ["no"],
        "C12": "Грузовые перевозки по России и в Азербайджан, парк — импортные тягачи",
        "H01": "yes", "H02": "yes", "H03": "yes",
    }, ["цены на топливо грузоперевозки", "экспорт импорт Азербайджан логистика"]),

    ("U_212593", "hospitality_food", {
        "C01": ["b2c"], "C05": "mid", "C06": "gt25", "C08": "no", "C09": "growth",
        "C12": "Сеть ресторанов, активно открываем новые точки, часть персонала — мигранты",
        "HF01": "yes", "HF02": "yes", "HF03": "yes",
    }, ["дефицит персонала общепит", "агрегаторы доставки еды комиссия"]),

    ("U_177693", "agriculture", {
        "C01": ["b2b"], "C05": "mid", "C08": "no", "C09": "growth", "C11": ["seasonal", "weather"],
        "C12": "Выращиваем овощи в теплицах, часть продукции экспортируем в Италию",
        "A01": "yes", "A02": "yes", "A03": "yes",
    }, ["субсидии сельское хозяйство теплицы", "экспорт овощей зависимость от погоды"]),

    ("U_211", "healthcare", {
        "C01": ["b2c"], "C05": "mid", "C08": "yes", "C09": "mature", "C10": "yes",
        "C12": "Сеть медицинских клиник, закупаем диагностическое оборудование из Швейцарии",
        "Q01": "yes", "Q02": "yes", "Q03": "no",
    }, ["импортное медицинское оборудование", "частная медицина регулирование лицензирование"]),

    ("U_61318", "manufacturing_mining", {
        "C01": ["b2b"], "C02": "floating", "C03": "yes", "C05": "mid", "C06": "15_25", "C07": "gt30",
        "C08": "no", "C09": "growth",
        "C12": "Производим металлопрофиль, станки и часть стали закупаем в Китае",
        "M01": ["components", "equipment"], "M02": "yes", "M03": "no", "M04": ["none"],
    }, ["цены на металл сталь курс юаня", "импорт оборудования из Китая санкции"]),
]


def main() -> None:
    kb = EconomicKB()
    out_dir = Path(__file__).parent / "_research_packets"
    out_dir.mkdir(exist_ok=True)
    for cid, branch, form, queries in COMPANIES:
        row = load_company_row(cid, DEFAULT_DATASET_DIR)
        graph = company_graph_profile(cid, str(DEFAULT_DATASET_DIR))
        context = build_context(row, form, graph)
        rag_hits = {q: kb.search(q, k=2) for q in queries}
        packet = {"company_id": cid, "branch": branch, "row": row, "form": form, "graph": graph,
                 "context": context, "rag_hits": rag_hits}
        (out_dir / f"{cid}.json").write_text(json.dumps(packet, ensure_ascii=False, indent=1), "utf-8")
        print(f"packet written: {cid} ({branch}), context {len(context)} chars, rag queries: {len(queries)}")


if __name__ == "__main__":
    main()
