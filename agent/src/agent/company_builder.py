"""Создание мок-компании из формы дашборда: файлы companies/<id>/* по тем же шаблонам, что в scripts/build_mock_companies.py.

Числа и теги считает код; facts и narrative собираются по шаблонам из введённых пользователем полей (LLM не участвует).
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field

from .schemas import UserRole

DIV = [(1, 3, "A"), (5, 9, "B"), (10, 33, "C"), (35, 35, "D"), (36, 39, "E"), (41, 43, "F"), (45, 47, "G"),
       (49, 53, "H"), (55, 56, "I"), (58, 63, "J"), (64, 66, "K"), (68, 68, "L"), (69, 75, "M"), (77, 82, "N"),
       (84, 84, "O"), (85, 85, "P"), (86, 88, "Q"), (90, 93, "R"), (94, 96, "S")]
PRODUCT_COLS = {"LOA": "CL_PRODUCT_LOA_MARK", "LEA": "CL_PRODUCT_LEA_MARK", "DEP": "CL_PRODUCT_DEP_MARK",
                "GAR": "CL_PRODUCT_GAR_MARK", "FACTORING": "FACTORING_MARK", "RKO": "CL_PRODUCT_RKO_MARK",
                "ZPP": "CL_PRODUCT_ZPP_MARK"}
PRODUCT_NAMES = {"LOA": "кредиты", "LEA": "лизинг", "DEP": "депозиты", "GAR": "банковские гарантии",
                 "FACTORING": "факторинг", "RKO": "РКО", "ZPP": "зарплатный проект"}
OWNERSHIP_OKFS = {"private": "ЧАСТНАЯ СОБСТВЕННОСТЬ", "state": "ГОСУДАРСТВЕННАЯ СОБСТВЕННОСТЬ",
                  "foreign_capital": "ИНОСТРАННАЯ СОБСТВЕННОСТЬ"}


class UserIn(BaseModel):
    name: str
    role: UserRole


class NewCompany(BaseModel):
    name: str = Field(min_length=2)
    okved_code: str = Field(pattern=r"^\d{2}(\.\d{1,2}){0,2}$")
    okved_name: str = Field(min_length=2)
    revenue_mln_rub: float = Field(gt=0)
    region: str = "Москва"
    city: str = "г. Москва"
    ownership: Literal["private", "state", "foreign_capital"] = "private"
    client_type: Literal["CLIENT", "PROSPECT"] = "CLIENT"
    age_gradation: str = "6-15"
    workers: str = "51-250"
    products: list[Literal["LOA", "LEA", "DEP", "GAR", "FACTORING", "RKO", "ZPP"]] = []
    trade_countries: list[str] = []
    drivers: list[str] = []
    does: str = ""
    earns: str = ""
    depends: str = ""
    weak: str = ""
    suppliers_by_okved: dict[str, float] = {}
    buyers_by_okved: dict[str, float] = {}
    users: list[UserIn] = []


def section(code: str) -> str | None:
    div = int(code[:2])
    return next((s for a, b, s in DIV if a <= div <= b), None)


def size_tier(rev_rub: float) -> str:
    return "micro" if rev_rub < 120e6 else "small" if rev_rub < 800e6 else "medium" if rev_rub < 2e9 else "large"


def next_company_id(companies_dir: Path) -> str:
    nums = [int(m.group(1)) for p in companies_dir.iterdir() if (m := re.fullmatch(r"U_M(\d+)", p.name))]
    return f"U_M{max(nums, default=0) + 1}"


def _facts(cid: str, c: NewCompany, sec: str, tier: str, cp: dict) -> list[dict]:
    f: list[dict] = []

    def add(statement, kind, basis, conf, value=None, unit=None, reasoning=None):
        f.append(dict(id=f"{cid}:f{len(f) + 1:02d}", statement=statement, kind=kind, value=value, unit=unit,
                      basis=basis, reasoning=reasoning, confidence=conf))

    add(f"Основной вид деятельности: {c.okved_name} (ОКВЭД {c.okved_code}, секция {sec}).", "observed",
        ["MAINOKVED_CODE", "MAINOKVED_NAME"], 0.95)
    size_word = {"micro": "микробизнес", "small": "малый бизнес", "medium": "средний бизнес", "large": "крупный бизнес"}[tier]
    add(f"Годовая выручка около {c.revenue_mln_rub / 1000:.1f} млрд ₽ — {size_word}.", "derived", ["REVENUE_COMPANY"],
        0.9, round(c.revenue_mln_rub / 1000, 1), "млрд ₽")
    add(f"Форма собственности: {OWNERSHIP_OKFS[c.ownership]}; тип клиента банка: {c.client_type}.", "observed",
        ["OKFS_NAME", "CL_TYPE"], 0.95)
    have = [PRODUCT_NAMES[p] for p in c.products]
    add("Продукты банка у компании: " + (", ".join(have) if have else "нет действующих продуктов") + ".", "observed",
        [PRODUCT_COLS[p] for p in c.products] or ["CL_PRODUCT_RKO_MARK"], 0.95)
    if c.trade_countries:
        add("Ведёт внешнеэкономическую деятельность; страны по данным ФТС: " + ", ".join(c.trade_countries) + ".",
            "observed", ["FTS_FLAG", "FTS_COUNTRY_NAME"], 0.9)
    add(f"Регион регистрации: {c.region} ({c.city}).", "observed", ["REGION", "CITY"], 0.95)
    for label, key in (("поставщики по доле платежей", "suppliers_by_okved"), ("покупатели по доле поступлений", "buyers_by_okved")):
        top = list(cp[key].items())[:2]
        if top:
            add(f"Основные {label}: " + ", ".join(f"секция {k} — {v:.0%}" for k, v in top) + ".", "derived",
                ["df_Uid_payment_hack"], 0.8, top[0][1], "доля")
    if "LOA" in c.products or "LEA" in c.products:
        add("Вероятно, чувствительна к ключевой ставке: есть кредитные/лизинговые обязательства.", "estimate",
            ["CL_PRODUCT_LOA_MARK", "CL_PRODUCT_LEA_MARK"], 0.6,
            reasoning="Наличие кредита или лизинга означает обслуживание долга по плавающей или пересматриваемой ставке; "
                      "размер долга в данных отсутствует.")
    if c.trade_countries:
        add("Вероятно, подвержена валютному риску: закупки у зарубежных поставщиков.", "estimate",
            ["FTS_FLAG", "FTS_COUNTRY_NAME"], 0.6,
            reasoning="Компания значится в базе ФТС; валюта расчётов и доля импорта в себестоимости в данных отсутствуют.")
    return f


def _narrative(c: NewCompany, cp: dict) -> str:
    top = lambda d: ", ".join(f"{k} ({v:.0%})" for k, v in list(d.items())[:3]) or "нет данных"  # noqa: E731
    return (f"# {c.name}\n\n## Чем занимается\n{c.does or 'Не указано.'} ОКВЭД {c.okved_code}, {c.region}.\n\n"
            f"## Как зарабатывает\n{c.earns or 'Не указано.'} Годовая выручка около {c.revenue_mln_rub / 1000:.1f} млрд ₽.\n\n"
            f"## От чего зависит\n{c.depends or 'Не указано.'}\n\n## Уязвимости\n{c.weak or 'Не указано.'}\n\n"
            f"## Контрагенты\nПоставщики по секциям ОКВЭД: {top(cp['suppliers_by_okved'])}. "
            f"Покупатели: {top(cp['buyers_by_okved'])}.\n\n"
            f"## Что известно из банковских данных\nПродукты банка: {', '.join(c.products) or 'нет'}. "
            f"Страны ВЭД: {', '.join(c.trade_countries) or 'не ведёт'}.\n\n"
            "## Чего не знаем\nдолговая нагрузка и график платежей; валюта расчётов; структура себестоимости.\n")


def create_company(data_dir: Path, c: NewCompany) -> str:
    cdir = data_dir / "companies"
    cid = next_company_id(cdir)
    sec = section(c.okved_code)
    if sec is None:
        raise ValueError(f"неизвестный код ОКВЭД {c.okved_code}")
    rev = c.revenue_mln_rub * 1e6
    tier = size_tier(rev)
    countries = [x.strip().upper() for x in c.trade_countries if x.strip()]
    c = c.model_copy(update={"trade_countries": countries})
    row = {"SYNTHETIC_U": cid, "ORG_TYPE": "КОММ_ОРГ", "OKFS_NAME": OWNERSHIP_OKFS[c.ownership],
           "COMPANY_AGE_YEARS_GRADATION": c.age_gradation, "ECO_MARK_LABEL": "Стабильный", "MAINOKVED_CODE": c.okved_code,
           "MAINOKVED_NAME": c.okved_name, "NEGATIVEMARK": 0, "AMOUNT_WORKERS_FNS_GRADATION": c.workers,
           "AMOUNT_WORKERS_SPARK_GRADATION": None, "CL_TYPE": c.client_type,
           **{col: int(p in c.products) for p, col in PRODUCT_COLS.items()},
           "FTS_FLAG": int(bool(countries)), "FTS_COUNTRY_NAME": ", ".join(countries) or None,
           "REVENUE_COMPANY": int(rev), "GROUP_ID": f"group_{cid}", "CITY": c.city, "REGION": c.region}
    derived = {"revenue_mln_rub": c.revenue_mln_rub, "okved_section": sec, "size_tier": tier, "ownership": c.ownership}
    tags = {"okved_sections": [sec], "okved_codes": [c.okved_code],
            "products": list(c.products) + (["FOREIGN_TRADE"] if countries else []), "trade_countries": countries,
            "regions": [c.region], "size": tier, "ownership": c.ownership, "drivers": c.drivers}
    cp = {"suppliers_by_okved": c.suppliers_by_okved, "buyers_by_okved": c.buyers_by_okved,
          "share_counterparties_with_fts": 0, "top_counterparty_share": 0, "profile_coverage": 0,
          "n_suppliers": len(c.suppliers_by_okved), "n_buyers": len(c.buyers_by_okved)}
    out = cdir / cid
    out.mkdir(parents=True)
    w = lambda n, o: (out / n).write_text(json.dumps(o, ensure_ascii=False, indent=2), encoding="utf-8")  # noqa: E731
    w("meta.json", {"name": c.name, "fictional_name": True, "created_in_dashboard": True})
    w("raw.json", {"row": row, "dictionary": {}, "derived": derived})
    w("tags.json", tags)
    w("counterparties.json", cp)
    w("facts.json", _facts(cid, c, sec, tier, cp))
    (out / "narrative.md").write_text(_narrative(c, cp), encoding="utf-8")
    users_path = cdir / "users.yaml"
    users = yaml.safe_load(users_path.read_text(encoding="utf-8")) or {}
    roles = c.users or [UserIn(name="Генеральный директор", role="ceo"), UserIn(name="Финансовый директор", role="cfo")]
    users[cid] = [{"user_id": f"{cid}_u{i}", "name": u.name, "role": u.role} for i, u in enumerate(roles, 1)]
    users_path.write_text(yaml.safe_dump(users, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return cid
