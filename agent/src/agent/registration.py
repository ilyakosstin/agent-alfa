"""Регистрация бизнеса: Synthetic ID из данных кейса → «вот какой у вас бизнес» → уточнения (описание и анкета) → роли.

Данные таблицы (ОКВЭД, регион, выручка, продукты банка, ВЭД, контрагенты) в реальности приходят из Альфа-Бизнеса, поэтому
их пользователь не вводит: по ним собирается профиль, а ответы анкеты, которые из них следуют, заполняются заранее и
блокируются (`locked`), чтобы описание и анкета не противоречили данным. Остальное пользователь уточняет сам.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from news_rating.profile import validate_answers
from news_rating.resources import Resources

from .company_builder import PRODUCT_NAMES
from .company_import import SECTION_NAMES

SIZE_WORDS = {"micro": "микробизнес", "small": "малый бизнес", "medium": "средний бизнес", "large": "крупный бизнес"}


@lru_cache(maxsize=2)
def resources(root: str) -> Resources:
    return Resources.load(root)


def _norm(s: str) -> str:
    s = s.lower().replace("ё", "е")
    s = re.sub(r"\b(г|гор|обл|респ)\.?\s", " ", s)
    return re.sub(r"[^a-zа-я0-9]+", " ", s).strip()


def _tag_by_name(res: Resources, facet: str, name: str | None) -> str | None:
    if not name:
        return None
    n = _norm(name)
    tags = [t for t in res.tags_doc["tags"] if t["facet"] == facet]
    for t in tags:
        if _norm(t["name"]) == n or any(_norm(a) == n for a in t.get("aliases", [])):
            return t["id"]
    for t in tags:
        tn = _norm(t["name"])
        if len(tn) > 3 and (tn in n or n in tn):
            return t["id"]
    return None


def _industry_tag(res: Resources, okved: str, sec: str | None) -> str | None:
    ids = {t["id"] for t in res.tags_doc["tags"] if t["facet"] == "INDUSTRY"}
    parts = str(okved).split(".")
    for i in range(len(parts), 0, -1):
        tid = "INDUSTRY." + ".".join(parts[:i])
        if tid in ids:
            return tid
    return f"INDUSTRY.{sec}" if sec and f"INDUSTRY.{sec}" in ids else None


def _stage(label: str | None) -> str | None:
    s = (label or "").lower()
    if "рожд" in s or "старт" in s:
        return "startup"
    if "рост" in s:
        return "growth"
    if "спад" in s or "кризис" in s or "банкр" in s:
        return "distress"
    if s:
        return "mature"
    return None


def prefill(res: Resources, bundle: dict) -> tuple[dict, dict[str, str], list[str]]:
    """Ответы анкеты, которые следуют из данных таблицы: (answers, пояснение по вопросу, заблокированные вопросы)."""
    row, derived, tags = bundle["raw"]["row"], bundle["raw"]["derived"], bundle["tags"]
    answers: dict[str, Any] = {}
    notes: dict[str, str] = {}
    locked: list[str] = []
    ind = _industry_tag(res, row["MAINOKVED_CODE"], derived.get("okved_section"))
    if ind:
        answers["Q01"] = [{"tag": ind, "share": 100}]
        notes["Q01"] = f"Основной ОКВЭД {row['MAINOKVED_CODE']}: {row.get('MAINOKVED_NAME')}"
        locked.append("Q01")
    reg = _tag_by_name(res, "REGION", row.get("REGION"))
    if reg:
        answers["Q03"] = [reg]
        notes["Q03"] = f"Регион регистрации: {row.get('REGION')}. Добавьте другие регионы, если активы есть и там."
    rev = float(row.get("REVENUE_COMPANY") or 0)
    if rev:
        answers["Q19"] = "lt1" if rev < 1e9 else "1_15" if rev < 15e9 else "gt15"
        notes["Q19"] = f"Выручка по данным банка: {rev / 1e9:.1f} млрд ₽"
        locked.append("Q19")
    st = _stage(row.get("ECO_MARK_LABEL"))
    if st:
        answers["Q20"] = st
        notes["Q20"] = f"Стадия по данным банка: «{row.get('ECO_MARK_LABEL')}»"
    products = set(tags.get("products", []))
    fin = [v for p, v in (("LEA", "leasing"), ("DEP", "deposits"), ("FACTORING", "factoring")) if p in products]
    if fin:
        answers["Q14"] = fin
        notes["Q14"] = "По продуктам в Альфа-Банке: " + ", ".join(PRODUCT_NAMES[p] for p in ("LEA", "DEP", "FACTORING") if p in products)
    if "LOA" in products:
        notes["Q12"] = "В Альфа-Банке у компании есть кредит — уточните тип ставки."
    countries = tags.get("trade_countries") or []
    if countries:
        ids = [t for c in countries if (t := _tag_by_name(res, "COUNTRY", c))]
        notes["Q05"] = notes["Q07"] = f"По данным ФТС компания ведёт ВЭД: {', '.join(c.title() for c in countries)}. Укажите, экспорт это или импорт."
        if ids:
            notes["Q06"] = notes["Q09"] = "Страны ВЭД по данным ФТС: " + ", ".join(c.title() for c in countries)
    else:
        notes["Q05"] = notes["Q07"] = "По данным ФТС внешнеэкономической деятельности нет."
    return answers, notes, locked


def summary(bundle: dict) -> dict:
    """«Вот какой у вас бизнес» — короткая сводка по данным таблицы, без полотен текста."""
    row, derived, tags, cp = bundle["raw"]["row"], bundle["raw"]["derived"], bundle["tags"], bundle["counterparties"]
    links = bundle.get("links") or {}
    sec = derived.get("okved_section")
    top = lambda d: [{"section": k, "name": SECTION_NAMES.get(k, k), "share": v} for k, v in list(d.items())[:3]]  # noqa: E731
    return {
        "industry": row.get("MAINOKVED_NAME"), "okved": str(row.get("MAINOKVED_CODE")), "sector": SECTION_NAMES.get(sec or "", ""),
        "region": row.get("REGION"), "city": row.get("CITY"), "revenue_bln_rub": round(float(row.get("REVENUE_COMPANY") or 0) / 1e9, 1),
        "size": SIZE_WORDS.get(derived.get("size_tier"), derived.get("size_tier")), "age_years": row.get("COMPANY_AGE_YEARS_GRADATION"),
        "workers": row.get("AMOUNT_WORKERS_FNS_GRADATION"), "stage": row.get("ECO_MARK_LABEL"), "ownership": row.get("OKFS_NAME"),
        "products": [PRODUCT_NAMES[p] for p in tags.get("products", []) if p in PRODUCT_NAMES],
        "trade_countries": [c.title() for c in tags.get("trade_countries", [])],
        "suppliers": top(cp.get("suppliers_by_okved", {})), "buyers": top(cp.get("buyers_by_okved", {})),
        "group_size": links.get("group_size", 0), "linked_by_people": links.get("linked_by_people", 0),
        "drivers": tags.get("drivers", []),
    }


def check_answers(res: Resources, answers: dict) -> list[str]:
    """Ошибки анкеты: формат (news_rating) и незаполненные обязательные вопросы."""
    errs = validate_answers(res, answers)
    for q in res.questionnaire["questions"]:
        a = answers.get(q["id"])
        if q.get("required") and (a is None or a == "" or a == [] or a == {}):
            errs.append(f"{q['id']}: обязательный вопрос — {q['text']}")
    return errs


def clean_answers(answers: dict) -> dict:
    return {k: v for k, v in answers.items() if v not in (None, "", [], {})}


def with_description(bundle: dict, description: str) -> dict:
    """Описание бизнеса со слов компании — в профиль (narrative), чтобы агент его видел."""
    d = description.strip()
    if not d:
        return bundle
    nar = re.sub(r"\n## Со слов компании\n.*?(?=\n## |\Z)", "", bundle["narrative"], flags=re.S)
    head, sep, rest = nar.partition("\n## ")
    return {**bundle, "narrative": f"{head}\n## Со слов компании\n{d}\n{sep}{rest}" if sep else f"{nar}\n## Со слов компании\n{d}\n"}


def resources_root(cfg) -> Path:
    return cfg.rating_resources
