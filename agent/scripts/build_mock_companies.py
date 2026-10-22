"""Одноразовый генератор mock_data/companies/* из реальных строк data/df_Uid_data_hack.csv (SPEC §6.3).

Запуск (нужен pandas): ../.venv/bin/python scripts/build_mock_companies.py
raw / tags / counterparties считает код; facts собираются кодом по шаблонам; narrative — шаблон из подготовленных
ниже формулировок. Боевой вариант facts / narrative / drivers делает LLM-профайлер (см. TODO.md).
Названия вымышленные.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT.parent / "data"
OUT = ROOT / "mock_data" / "companies"

# company_id → (вымышленное название, drivers, текстовые блоки narrative, пользователи)
COMPANIES = {
    "U_5658": dict(
        name="СтройАльянс Групп (вымышленное название)", drivers=["key_rate", "credit_market", "metals", "labor"],
        does="Генеральный подрядчик и застройщик жилых комплексов в Москве; строит силами субподрядчиков, часть проектов ведёт в Польше и Испании (закупки материалов и оборудования).",
        earns="Выручка от продажи квартир и подрядных работ по госзаказам; расчёты с дольщиками через эскроу.",
        depends="Стоимость заёмных денег (проектное финансирование, лизинг строительной техники), спрос на жильё и условия ипотеки, цены на металл и бетон, доступность рабочих.",
        weak="Лизинговые платежи по технике и кредитная нагрузка растут при высокой ставке; спрос падает при ужесточении льготной ипотеки; импортные комплектующие зависят от курса.",
        users=[("u1", "Генеральный директор", "ceo"), ("u2", "Финансовый директор", "cfo"), ("u3", "Руководитель казначейства", "treasurer")]),
    "U_1941": dict(
        name="ТрейдИмпорт Восток (вымышленное название)", drivers=["usd_rub", "cny_rub", "key_rate", "consumer_demand"],
        does="Оптовый импортёр бытовых приборов и электроники из Китая, Египта и Турции; склады в Москве, поставки в сети розницы.",
        earns="Маржа на перепродаже импортных товаров; оборот поддерживается кредитами и лизингом транспорта.",
        depends="Курс юаня и доллара, таможенные пошлины и логистика, потребительский спрос в рознице, стоимость оборотного капитала.",
        weak="Валютный риск при предоплате поставщикам; рост пошлин ударяет по марже; высокая ставка удорожает оборотное финансирование.",
        users=[("u1", "Владелец", "owner"), ("u2", "Главный бухгалтер", "accountant"), ("u3", "Финансовый директор", "cfo")]),
    "U_44792": dict(
        name="ИнфоСервис Технологии (вымышленное название)", drivers=["labor", "budget", "consumer_demand"],
        does="Разработчик заказного ПО и интегратор для банков и госсектора, Москва.",
        earns="Проектная и подписочная выручка от корпоративных и государственных заказчиков.",
        depends="Рынок труда разработчиков и ФОТ, госзаказ и бюджетные расходы на цифровизацию, налоговые льготы для IT, регулирование данных.",
        weak="Дефицит кадров и рост зарплат; зависимость от бюджетных циклов; отмена льгот по взносам резко повышает нагрузку.",
        users=[("u1", "Генеральный директор", "ceo"), ("u2", "Финансовый директор", "cfo")]),
    "U_276153": dict(
        name="ПроектБюро Столица (вымышленное название)", drivers=["budget", "credit_market", "key_rate"],
        does="Проектная организация: инженерные изыскания и проектирование объектов капитального строительства, Москва. Потенциальный клиент банка.",
        earns="Договоры на проектирование с девелоперами и госзаказчиками.",
        depends="Объём нового строительства и инвестиционных программ, бюджетное финансирование, сроки экспертизы.",
        weak="Сокращение стройки при дорогом кредите откладывает заказы; кассовые разрывы при задержке оплаты заказчиками.",
        users=[("u1", "Генеральный директор", "ceo"), ("u2", "Главный бухгалтер", "accountant")]),
    "U_212593": dict(
        name="Вкусный Двор Холдинг (вымышленное название)", drivers=["consumer_demand", "grain_food", "labor", "key_rate"],
        does="Сеть ресторанов и кафе в Москве, центральная кухня и доставка.",
        earns="Выручка от посетителей и доставки; расширение сети финансируется лизингом оборудования.",
        depends="Потребительский спрос и доходы населения, цены на продукты, зарплаты персонала, арендные ставки, санитарные и технические требования к общепиту.",
        weak="Рост цен на мясо и зерно сжимает маржу; дефицит персонала; высокая ставка удорожает лизинг при инвестиционной программе.",
        users=[("u1", "Генеральный директор", "ceo"), ("u2", "Финансовый директор", "cfo"), ("u3", "Главный бухгалтер", "accountant")]),
}

DIV = [(1, 3, "A"), (5, 9, "B"), (10, 33, "C"), (35, 35, "D"), (36, 39, "E"), (41, 43, "F"), (45, 47, "G"),
       (49, 53, "H"), (55, 56, "I"), (58, 63, "J"), (64, 66, "K"), (68, 68, "L"), (69, 75, "M"), (77, 82, "N"),
       (84, 84, "O"), (85, 85, "P"), (86, 88, "Q"), (90, 93, "R"), (94, 96, "S")]
PRODUCTS = {"CL_PRODUCT_LOA_MARK": "LOA", "CL_PRODUCT_LEA_MARK": "LEA", "CL_PRODUCT_DEP_MARK": "DEP",
            "CL_PRODUCT_GAR_MARK": "GAR", "FACTORING_MARK": "FACTORING", "CL_PRODUCT_RKO_MARK": "RKO",
            "CL_PRODUCT_ZPP_MARK": "ZPP"}


def section(code) -> str | None:
    try:
        div = int(str(code)[:2])
    except ValueError:
        return None
    return next((s for a, b, s in DIV if a <= div <= b), None)


def size_tier(rev: float) -> str:
    return "micro" if rev < 120e6 else "small" if rev < 800e6 else "medium" if rev < 2e9 else "large"


def ownership(okfs: str) -> str:
    o = (okfs or "").upper()
    return "foreign_capital" if "ИНОСТР" in o else "state" if ("ГОСУДАР" in o or "МУНИЦИП" in o) else "private"


def column_dictionary() -> dict[str, str]:
    text = (ROOT.parent / "column_description.md").read_text(encoding="utf-8")
    part = text.split("3. Юридические лица")[1]
    out, cur = {}, None
    for line in part.splitlines():
        m = re.match(r"\s*([A-Z_]+)\s+[—-]\s+(.*)", line)
        if m:
            cur = m.group(1)
            out[cur] = m.group(2).strip()
        elif cur and line.strip():
            out[cur] += " " + line.strip()
    return out


def clean(v):
    if pd.isna(v):
        return None
    return int(v) if isinstance(v, float) and v.is_integer() and abs(v) < 1e15 else (float(v) if isinstance(v, float) else v)


def counterparties(cid: str, prof: pd.DataFrame, pay: pd.DataFrame) -> dict:
    p = pay[((pay.PAYER == cid) | (pay.BENEFICIARY == cid)) & (pay.PAYER != pay.BENEFICIARY)]
    sup = p[p.PAYER == cid].groupby("BENEFICIARY").PAY_AMT.sum()    # мы платим → поставщики
    buy = p[p.BENEFICIARY == cid].groupby("PAYER").PAY_AMT.sum()    # нам платят → покупатели

    def by_sec(s: pd.Series) -> dict:
        if s.empty:
            return {}
        secs = s.index.map(lambda u: prof.get(u, {}).get("sec"))
        df = pd.DataFrame({"sec": secs, "amt": s.values}).dropna()
        return {k: round(float(v) / float(s.sum()), 4) for k, v in df.groupby("sec").amt.sum().sort_values(ascending=False).items()}

    allc = pd.concat([sup, buy]).groupby(level=0).sum()
    known = [u for u in allc.index if u in prof]
    return {
        "suppliers_by_okved": by_sec(sup), "buyers_by_okved": by_sec(buy),
        "share_counterparties_with_fts": round(sum(prof[u]["fts"] for u in known) / len(allc), 4) if len(allc) else 0,
        "top_counterparty_share": round(float(allc.max() / allc.sum()), 4) if len(allc) else 0,
        "profile_coverage": round(len(known) / len(allc), 4) if len(allc) else 0,
        "n_suppliers": int(len(sup)), "n_buyers": int(len(buy)),
    }


def facts_for(cid: str, row: dict, derived: dict, tags: dict, cp: dict, spec: dict) -> list[dict]:
    f: list[dict] = []

    def add(statement, kind, basis, conf, value=None, unit=None, reasoning=None):
        f.append(dict(id=f"{cid}:f{len(f) + 1:02d}", statement=statement, kind=kind, value=value, unit=unit,
                      basis=basis, reasoning=reasoning, confidence=conf))

    add(f"Основной вид деятельности: {row['MAINOKVED_NAME']} (ОКВЭД {row['MAINOKVED_CODE']}, секция {derived['okved_section']}).",
        "observed", ["MAINOKVED_CODE", "MAINOKVED_NAME"], 0.95)
    add(f"Годовая выручка около {derived['revenue_mln_rub'] / 1000:.1f} млрд ₽ — крупный бизнес.", "derived",
        ["REVENUE_COMPANY"], 0.9, round(derived["revenue_mln_rub"] / 1000, 1), "млрд ₽")
    add(f"Форма собственности: {row['OKFS_NAME']}; тип клиента банка: {row['CL_TYPE']}.", "observed",
        ["OKFS_NAME", "CL_TYPE"], 0.95)
    names = {"LOA": "кредиты", "LEA": "лизинг", "DEP": "депозиты", "GAR": "банковские гарантии",
             "FACTORING": "факторинг", "RKO": "РКО", "ZPP": "зарплатный проект"}
    have = [names[p] for p in tags["products"] if p in names]
    add("Продукты банка у компании: " + (", ".join(have) if have else "нет действующих продуктов") + ".", "observed",
        [c for c, p in PRODUCTS.items() if p in tags["products"]] or ["CL_PRODUCT_RKO_MARK"], 0.95)
    if tags["trade_countries"]:
        add("Ведёт внешнеэкономическую деятельность; страны по данным ФТС: " + ", ".join(tags["trade_countries"]) + ".",
            "observed", ["FTS_FLAG", "FTS_COUNTRY_NAME"], 0.9)
    add(f"Регион регистрации: {row['REGION']} ({row['CITY']}).", "observed", ["REGION", "CITY"], 0.95)
    add(f"Стадия бизнеса «{row['ECO_MARK_LABEL']}», возраст компании {row['COMPANY_AGE_YEARS_GRADATION']} лет; "
        f"принадлежит группе {row['GROUP_ID']}.", "observed", ["ECO_MARK_LABEL", "COMPANY_AGE_YEARS_GRADATION", "GROUP_ID"], 0.9)
    top_s = list(cp["suppliers_by_okved"].items())[:2]
    if top_s:
        add("Основные поставщики по доле платежей: " + ", ".join(f"секция {k} — {v:.0%}" for k, v in top_s) + ".",
            "derived", ["df_Uid_payment_hack"], 0.8, top_s[0][1], "доля")
    top_b = list(cp["buyers_by_okved"].items())[:2]
    if top_b:
        add("Основные покупатели по доле поступлений: " + ", ".join(f"секция {k} — {v:.0%}" for k, v in top_b) + ".",
            "derived", ["df_Uid_payment_hack"], 0.8, top_b[0][1], "доля")
    if cp["top_counterparty_share"]:
        add(f"Крупнейший контрагент даёт {cp['top_counterparty_share']:.0%} оборота; доля контрагентов с ВЭД — "
            f"{cp['share_counterparties_with_fts']:.0%} (покрытие профилями {cp['profile_coverage']:.0%}).",
            "derived", ["df_Uid_payment_hack"], 0.7, cp["top_counterparty_share"], "доля")
    if "LOA" in tags["products"] or "LEA" in tags["products"]:
        add("Вероятно, чувствительна к ключевой ставке: есть кредитные/лизинговые обязательства.", "estimate",
            ["CL_PRODUCT_LOA_MARK", "CL_PRODUCT_LEA_MARK"], 0.6,
            reasoning="Наличие кредита или лизинга означает обслуживание долга по плавающей или пересматриваемой ставке; "
                      "размер долга в данных отсутствует.")
    if tags["trade_countries"]:
        add("Вероятно, подвержена валютному риску: закупки у зарубежных поставщиков.", "estimate",
            ["FTS_FLAG", "FTS_COUNTRY_NAME"], 0.6,
            reasoning="Компания значится в базе ФТС; валюта расчётов и доля импорта в себестоимости в данных отсутствуют.")
    return f


def narrative(spec: dict, row: dict, derived: dict, tags: dict, cp: dict) -> str:
    gaps = ["долговая нагрузка и график платежей по кредитам и лизингу", "валюта расчётов с поставщиками и покупателями",
            "структура себестоимости и маржинальность"]
    top_s = ", ".join(f"{k} ({v:.0%})" for k, v in list(cp["suppliers_by_okved"].items())[:3]) or "нет данных"
    top_b = ", ".join(f"{k} ({v:.0%})" for k, v in list(cp["buyers_by_okved"].items())[:3]) or "нет данных"
    prods = ", ".join(tags["products"]) or "нет"
    return (f"# {spec['name']}\n\n"
            f"## Чем занимается\n{spec['does']} ОКВЭД {row['MAINOKVED_CODE']}, {row['REGION']}.\n\n"
            f"## Как зарабатывает\n{spec['earns']} Годовая выручка около {derived['revenue_mln_rub'] / 1000:.1f} млрд ₽.\n\n"
            f"## От чего зависит\n{spec['depends']}\n\n"
            f"## Уязвимости\n{spec['weak']}\n\n"
            f"## Контрагенты\nПоставщики по секциям ОКВЭД: {top_s}. Покупатели: {top_b}. "
            f"Крупнейший контрагент — {cp['top_counterparty_share']:.0%} оборота.\n\n"
            f"## Что известно из банковских данных\nПродукты банка: {prods}. "
            f"Страны ВЭД: {', '.join(tags['trade_countries']) or 'не ведёт'}. Группа: {row['GROUP_ID']}.\n\n"
            f"## Чего не знаем\n" + "; ".join(gaps) + ".\n")


def main() -> None:
    d = pd.read_csv(DATA / "df_Uid_data_hack.csv", sep=";")
    d["sec"] = d.MAINOKVED_CODE.map(section)
    prof = {r.SYNTHETIC_U: {"sec": r.sec, "fts": float(r.FTS_FLAG == 1)} for r in d.itertuples()}
    pay = pd.read_csv(DATA / "df_Uid_payment_hack.csv", sep=";")
    dic = column_dictionary()
    users = {}
    for cid, spec in COMPANIES.items():
        r = d[d.SYNTHETIC_U == cid].iloc[0]
        row = {k: clean(v) for k, v in r.drop("sec").items()}
        sec = section(row["MAINOKVED_CODE"])
        derived = dict(revenue_mln_rub=round(row["REVENUE_COMPANY"] / 1e6, 1), okved_section=sec,
                       size_tier=size_tier(row["REVENUE_COMPANY"]), ownership=ownership(row["OKFS_NAME"]))
        tags = dict(okved_sections=[sec], okved_codes=[str(row["MAINOKVED_CODE"])],
                    products=[p for c, p in PRODUCTS.items() if row.get(c) == 1] + (["FOREIGN_TRADE"] if row["FTS_FLAG"] == 1 else []),
                    trade_countries=[c.strip() for c in str(row["FTS_COUNTRY_NAME"] or "").split(",") if c.strip()],
                    regions=[row["REGION"]], size=derived["size_tier"], ownership=derived["ownership"],
                    drivers=spec["drivers"])
        cp = counterparties(cid, prof, pay)
        out = OUT / cid
        out.mkdir(parents=True, exist_ok=True)
        w = lambda n, o: (out / n).write_text(json.dumps(o, ensure_ascii=False, indent=2), encoding="utf-8")
        w("meta.json", {"name": spec["name"], "fictional_name": True})
        w("raw.json", {"row": row, "dictionary": {k: dic.get(k, "") for k in row}, "derived": derived})
        w("tags.json", tags)
        w("counterparties.json", cp)
        w("facts.json", facts_for(cid, row, derived, tags, cp, spec))
        (out / "narrative.md").write_text(narrative(spec, row, derived, tags, cp), encoding="utf-8")
        users[cid] = [dict(user_id=f"{cid}_{u}", name=n, role=role) for u, n, role in spec["users"]]
        print(cid, sec, derived["size_tier"], tags["products"], cp["suppliers_by_okved"], cp["buyers_by_okved"])
    (OUT / "users.yaml").write_text(yaml.safe_dump(users, allow_unicode=True, sort_keys=False), encoding="utf-8")


if __name__ == "__main__":
    main()
