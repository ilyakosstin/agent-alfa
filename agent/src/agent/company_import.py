"""Профиль любой компании из данных кейса (`../data/*.csv`) → `mock_data/companies/<id>/` в формате MockCompanyRepo.

Числа, теги, контрагенты, группа и связи через физлиц считает код. Описание бизнеса (narrative) по умолчанию собирается
шаблоном из этих фактов; с `llm=True` быстрая модель **только формулирует** разделы «чем занимается / как зарабатывает /
от чего зависит / уязвимости» по фактам, а код отбрасывает раздел, если в нём появились числа, которых нет в фактах.
Названия компаний в данных нет — профиль называется по ОКВЭД и id.
"""
from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

import yaml

from .company_builder import DIV, PRODUCT_COLS, PRODUCT_NAMES, size_tier

FILES = {"companies": "df_Uid_data_hack.csv", "payments": "df_Uid_payment_hack.csv", "people": "df_Fid_Uid_link_hack.csv"}

# Макрофакторы news_parser (config/taxonomy.yaml), от которых обычно зависит секция ОКВЭД. Подсказка агенту, не оценка.
SECTION_DRIVERS = {
    "A": ["grain_food", "consumer_demand"], "B": ["oil", "gas", "metals", "usd_rub"], "C": ["metals", "usd_rub", "gdp_growth"],
    "D": ["gas", "budget"], "E": ["budget"], "F": ["key_rate", "credit_market", "metals"],
    "G": ["consumer_demand", "usd_rub", "cny_rub"], "H": ["oil", "gdp_growth"], "I": ["consumer_demand", "grain_food", "labor"],
    "J": ["labor", "budget"], "K": ["key_rate", "ofz_yields", "credit_market"], "L": ["key_rate", "credit_market"],
    "M": ["budget", "gdp_growth"], "N": ["gdp_growth", "labor"], "O": ["budget"], "P": ["budget", "labor"],
    "Q": ["budget", "labor"], "R": ["consumer_demand"], "S": ["consumer_demand"],
}
SECTION_NAMES = {
    "A": "сельское хозяйство", "B": "добыча полезных ископаемых", "C": "обрабатывающие производства",
    "D": "энергетика", "E": "водоснабжение и отходы", "F": "строительство", "G": "торговля", "H": "транспорт и логистика",
    "I": "гостиницы и общепит", "J": "IT и связь", "K": "финансы", "L": "недвижимость", "M": "профессиональные услуги",
    "N": "административные услуги", "O": "госуправление", "P": "образование", "Q": "здравоохранение",
    "R": "культура и спорт", "S": "прочие услуги",
}


def section(code) -> str | None:
    try:
        div = int(str(code)[:2])
    except ValueError:
        return None
    return next((s for a, b, s in DIV if a <= div <= b), None)


def _num(v: str):
    if v in ("", None):
        return None
    try:
        f = float(v)
    except ValueError:
        return v
    return int(f) if f.is_integer() and abs(f) < 1e15 else f


def _ownership(okfs: str | None) -> str:
    o = (okfs or "").upper()
    return "foreign_capital" if "ИНОСТР" in o else "state" if ("ГОСУДАР" in o or "МУНИЦИП" in o) else "private"


def _read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter=";"))


@lru_cache(maxsize=2)
def _companies(dataset_dir: str) -> dict[str, dict]:
    """id → первая строка (в данных один id бывает в нескольких строках)."""
    out: dict[str, dict] = {}
    for r in _read(Path(dataset_dir) / FILES["companies"]):
        out.setdefault(r["SYNTHETIC_U"], {k: _num(v) if k not in ("MAINOKVED_CODE",) else v for k, v in r.items()})
    return out


def dataset_available(dataset_dir: Path) -> bool:
    return (dataset_dir / FILES["companies"]).exists()


def list_dataset_companies(dataset_dir: Path, min_revenue_rub: float = 15e9, q: str = "", limit: int = 200) -> list[dict]:
    """Компании датасета для выбора в интерфейсе: по умолчанию целевой сегмент кейса (выручка от 15 млрд ₽)."""
    rows = []
    ql = q.lower().strip()
    for cid, r in _companies(str(dataset_dir)).items():
        rev = r.get("REVENUE_COMPANY") or 0
        if rev < min_revenue_rub:
            continue
        if ql and ql not in f"{cid} {r.get('MAINOKVED_NAME', '')} {r.get('REGION', '')}".lower():
            continue
        rows.append({"id": cid, "okved": r["MAINOKVED_CODE"], "okved_name": r.get("MAINOKVED_NAME"),
                     "revenue_bln_rub": round(rev / 1e9, 1), "region": r.get("REGION"), "client_type": r.get("CL_TYPE")})
    rows.sort(key=lambda x: -x["revenue_bln_rub"])
    return rows[:limit]


def _counterparties(cid: str, dataset_dir: Path, prof: dict[str, dict]) -> dict:
    sup: Counter = Counter()
    buy: Counter = Counter()
    with (dataset_dir / FILES["payments"]).open(encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter=";"):
            payer, ben = r["PAYER"], r["BENEFICIARY"]
            if payer == ben or cid not in (payer, ben):
                continue
            amt = float(r["PAY_AMT"] or 0)
            if payer == cid:
                sup[ben] += amt         # мы платим → поставщики
            else:
                buy[payer] += amt       # нам платят → покупатели

    def by_sec(c: Counter) -> dict[str, float]:
        total = sum(c.values())
        if not total:
            return {}
        agg: Counter = Counter()
        for u, a in c.items():
            s = section(prof[u]["MAINOKVED_CODE"]) if u in prof else None
            if s:
                agg[s] += a
        return {k: round(v / total, 4) for k, v in agg.most_common()}

    allc = sup + buy
    total = sum(allc.values())
    known = [u for u in allc if u in prof]
    return {
        "suppliers_by_okved": by_sec(sup), "buyers_by_okved": by_sec(buy),
        "share_counterparties_with_fts": round(sum(1 for u in known if prof[u].get("FTS_FLAG") == 1) / len(allc), 4) if allc else 0,
        "top_counterparty_share": round(max(allc.values()) / total, 4) if total else 0,
        "profile_coverage": round(len(known) / len(allc), 4) if allc else 0,
        "n_suppliers": len(sup), "n_buyers": len(buy),
    }


def _links(cid: str, row: dict, dataset_dir: Path, prof: dict[str, dict]) -> dict:
    """Группа компаний (GROUP_ID) и компании, связанные общими физлицами."""
    group = [u for u, r in prof.items() if r.get("GROUP_ID") == row.get("GROUP_ID") and u != cid] if row.get("GROUP_ID") else []
    linked: set[str] = set()
    people_file = dataset_dir / FILES["people"]
    if people_file.exists():
        by_person: dict[str, set[str]] = defaultdict(set)
        for r in _read(people_file):
            by_person[r["SYNTHETIC_F"]].add(r["SYNTHETIC_U"])
        for comps in by_person.values():
            if cid in comps:
                linked |= comps - {cid}
    secs = lambda ids: dict(Counter(s for u in ids if u in prof and (s := section(prof[u]["MAINOKVED_CODE"]))).most_common(3))  # noqa: E731
    return {"group_size": len(group), "group_sections": secs(group), "linked_by_people": len(linked),
            "linked_sections": secs(linked)}


def _facts(cid: str, row: dict, derived: dict, tags: dict, cp: dict, links: dict) -> list[dict]:
    f: list[dict] = []

    def add(statement, kind, basis, conf, value=None, unit=None, reasoning=None):
        f.append(dict(id=f"{cid}:f{len(f) + 1:02d}", statement=statement, kind=kind, value=value, unit=unit,
                      basis=basis, reasoning=reasoning, confidence=conf))

    sec = derived["okved_section"]
    add(f"Основной вид деятельности: {row.get('MAINOKVED_NAME')} (ОКВЭД {row['MAINOKVED_CODE']}, секция {sec} — "
        f"{SECTION_NAMES.get(sec, '')}).", "observed", ["MAINOKVED_CODE", "MAINOKVED_NAME"], 0.95)
    size_word = {"micro": "микробизнес", "small": "малый бизнес", "medium": "средний бизнес", "large": "крупный бизнес"}
    add(f"Годовая выручка около {derived['revenue_mln_rub'] / 1000:.1f} млрд ₽ — {size_word[derived['size_tier']]}.",
        "derived", ["REVENUE_COMPANY"], 0.9, round(derived["revenue_mln_rub"] / 1000, 1), "млрд ₽")
    add(f"Форма собственности: {row.get('OKFS_NAME')}; тип клиента банка: {row.get('CL_TYPE')}.", "observed",
        ["OKFS_NAME", "CL_TYPE"], 0.95)
    have = [PRODUCT_NAMES[p] for p in tags["products"] if p in PRODUCT_NAMES]
    add("Продукты банка у компании: " + (", ".join(have) if have else "нет действующих продуктов") + ".", "observed",
        [PRODUCT_COLS[p] for p in tags["products"] if p in PRODUCT_COLS] or ["CL_PRODUCT_RKO_MARK"], 0.95)
    if tags["trade_countries"]:
        add("Ведёт внешнеэкономическую деятельность; страны по данным ФТС: " + ", ".join(tags["trade_countries"]) + ".",
            "observed", ["FTS_FLAG", "FTS_COUNTRY_NAME"], 0.9)
    add(f"Регион регистрации: {row.get('REGION')} ({row.get('CITY')}).", "observed", ["REGION", "CITY"], 0.95)
    stage = row.get("ECO_MARK_LABEL")
    add(f"Стадия бизнеса «{stage or 'нет данных'}», возраст компании {row.get('COMPANY_AGE_YEARS_GRADATION')} лет; "
        f"численность по ФНС: {row.get('AMOUNT_WORKERS_FNS_GRADATION') or 'нет данных'}.", "observed",
        ["ECO_MARK_LABEL", "COMPANY_AGE_YEARS_GRADATION", "AMOUNT_WORKERS_FNS_GRADATION"], 0.9)
    if row.get("NEGATIVEMARK") == 1:
        add("У ключевого собственника есть негативный признак (поле NEGATIVEMARK).", "observed", ["NEGATIVEMARK"], 0.9)
    for label, key in (("поставщики по доле платежей", "suppliers_by_okved"), ("покупатели по доле поступлений", "buyers_by_okved")):
        top = list(cp[key].items())[:2]
        if top:
            known = sum(cp[key].values())
            note = f" (отрасль известна для {known:.0%} суммы платежей)" if known < 0.8 else ""
            add(f"Основные {label}: " + ", ".join(f"секция {k} ({SECTION_NAMES.get(k, '')}) — {v:.0%}" for k, v in top)
                + note + ".", "derived", ["df_Uid_payment_hack"], 0.8, top[0][1], "доля")
    if cp["top_counterparty_share"]:
        add(f"Крупнейший контрагент даёт {cp['top_counterparty_share']:.0%} платёжного оборота; доля контрагентов с ВЭД — "
            f"{cp['share_counterparties_with_fts']:.0%} (покрытие профилями {cp['profile_coverage']:.0%}).",
            "derived", ["df_Uid_payment_hack"], 0.7, cp["top_counterparty_share"], "доля")
    if links["group_size"]:
        add(f"Входит в группу компаний ({links['group_size']} других компаний в данных, секции: "
            f"{', '.join(links['group_sections']) or 'нет данных'}) — события по компаниям группы тоже важны.",
            "derived", ["GROUP_ID"], 0.85, links["group_size"], "компаний")
    if links["linked_by_people"]:
        add(f"Через общих физлиц связана ещё с {links['linked_by_people']} компаниями (секции: "
            f"{', '.join(links['linked_sections']) or 'нет данных'}).", "derived", ["df_Fid_Uid_link_hack"], 0.7,
            links["linked_by_people"], "компаний")
    if "LOA" in tags["products"] or "LEA" in tags["products"]:
        add("Вероятно, чувствительна к ключевой ставке: есть кредитные/лизинговые обязательства.", "estimate",
            ["CL_PRODUCT_LOA_MARK", "CL_PRODUCT_LEA_MARK"], 0.6,
            reasoning="Наличие кредита или лизинга означает обслуживание долга по плавающей или пересматриваемой ставке; "
                      "размер долга в данных отсутствует.")
    if "DEP" in tags["products"]:
        add("Размещает депозиты: высокая ставка для неё — не только риск, но и доход на свободную ликвидность.", "estimate",
            ["CL_PRODUCT_DEP_MARK"], 0.6, reasoning="Наличие депозитного продукта; объём размещений в данных отсутствует.")
    if tags["trade_countries"]:
        add("Вероятно, подвержена валютному риску: расчёты с зарубежными контрагентами.", "estimate",
            ["FTS_FLAG", "FTS_COUNTRY_NAME"], 0.6,
            reasoning="Компания значится в базе ФТС; направление (экспорт или импорт) и валюта расчётов в данных отсутствуют.")
    return f


GAPS = ["направление ВЭД (экспорт или импорт) и валюта расчётов", "долговая нагрузка и тип ставки по кредитам",
        "структура себестоимости и маржинальность", "ключевые конкуренты и планы компании"]


def _narrative(name: str, row: dict, derived: dict, tags: dict, cp: dict, links: dict, ai: dict | None) -> str:
    top = lambda d: ", ".join(f"{k} — {SECTION_NAMES.get(k, k)} ({v:.0%})" for k, v in list(d.items())[:3]) or "нет данных"  # noqa: E731
    sec = derived["okved_section"]
    ai = ai or {}
    mark = " _(сформулировано AI по фактам выше)_" if ai else ""
    does = ai.get("does") or f"{row.get('MAINOKVED_NAME')} (секция {sec} — {SECTION_NAMES.get(sec, '')})."
    earns = ai.get("earns") or "Нет данных о модели выручки, кроме основного ОКВЭД и структуры платежей."
    depends = ai.get("depends") or ("Типичные для отрасли макрофакторы: " + ", ".join(tags["drivers"]) + ". "
                                    "Продукты банка и ВЭД — см. ниже.")
    weak = ai.get("weak") or "Не оценивались: нужна анкета (долг, валюта, себестоимость)."
    return (f"# {name}\n\n## Чем занимается\n{does}{mark} ОКВЭД {row['MAINOKVED_CODE']}, {row.get('REGION')}.\n\n"
            f"## Как зарабатывает\n{earns}{mark if ai.get('earns') else ''} Годовая выручка около "
            f"{derived['revenue_mln_rub'] / 1000:.1f} млрд ₽.\n\n"
            f"## От чего зависит\n{depends}{mark if ai.get('depends') else ''}\n\n"
            f"## Уязвимости\n{weak}{mark if ai.get('weak') else ''}\n\n"
            f"## Контрагенты\nПоставщики по секциям ОКВЭД: {top(cp['suppliers_by_okved'])}. "
            f"Покупатели: {top(cp['buyers_by_okved'])}. Крупнейший контрагент — {cp['top_counterparty_share']:.0%} оборота. "
            f"Группа: {links['group_size']} компаний; связей через физлиц: {links['linked_by_people']}.\n\n"
            f"## Что известно из банковских данных\nПродукты банка: {', '.join(tags['products']) or 'нет'}. "
            f"Страны ВЭД: {', '.join(tags['trade_countries']) or 'не ведёт'}.\n\n"
            f"## Чего не знаем\n" + "; ".join(GAPS) + ".\n")


_NUM = re.compile(r"\d+(?:[.,]\d+)?")


def _ai_sections(facts: list[dict], model_role: str = "fast") -> dict:
    """LLM формулирует 4 раздела описания по фактам. Раздел с числами не из фактов отбрасывается."""
    from openai import OpenAI

    from .config import Env

    env = Env()
    if not env.llm_api_key:
        return {}
    allowed = set(_NUM.findall(" ".join(f["statement"] for f in facts)))
    prompt = ("Ты аналитик банка. По фактам о компании напиши 4 коротких раздела (1–2 предложения каждый) на русском: "
              "does — чем занимается; earns — как зарабатывает; depends — от чего зависит; weak — уязвимости. "
              "Используй только факты ниже, ничего не выдумывай, не добавляй числа, которых нет в фактах; "
              "предположения помечай словом «вероятно». Ответ — только JSON {\"does\",\"earns\",\"depends\",\"weak\"}.\n\n"
              + "\n".join(f"- {f['statement']}" for f in facts))
    resp = OpenAI(base_url=env.llm_api_base_url, api_key=env.llm_api_key).chat.completions.create(
        model=env.model_id(model_role), messages=[{"role": "user", "content": prompt}], temperature=0,
        response_format={"type": "json_object"}, max_tokens=800)
    try:
        data = json.loads(resp.choices[0].message.content or "{}")
    except json.JSONDecodeError:
        return {}
    out = {}
    for k in ("does", "earns", "depends", "weak"):
        v = str(data.get(k) or "").strip()
        if v and set(_NUM.findall(v)) <= allowed:
            out[k] = v
    return out


def import_company(data_dir: Path, dataset_dir: Path, cid: str, *, llm: bool = False, name: str | None = None,
                   overwrite: bool = False) -> str:
    """Собрать профиль компании `cid` из датасета в `data_dir/companies/<cid>/`. Возвращает id."""
    prof = _companies(str(dataset_dir))
    row = prof.get(cid)
    if row is None:
        raise ValueError(f"компании {cid} нет в {FILES['companies']}")
    out = data_dir / "companies" / cid
    if out.exists() and not overwrite:
        raise FileExistsError(f"профиль {cid} уже есть (overwrite=True — пересобрать)")
    sec = section(row["MAINOKVED_CODE"])
    rev = float(row.get("REVENUE_COMPANY") or 0)
    derived = {"revenue_mln_rub": round(rev / 1e6, 1), "okved_section": sec, "size_tier": size_tier(rev),
               "ownership": _ownership(row.get("OKFS_NAME"))}
    countries = [c.strip() for c in str(row.get("FTS_COUNTRY_NAME") or "").split(",") if c.strip()]
    products = [p for p, col in PRODUCT_COLS.items() if row.get(col) == 1] + (["FOREIGN_TRADE"] if row.get("FTS_FLAG") == 1 else [])
    drivers = list(dict.fromkeys(SECTION_DRIVERS.get(sec or "", [])
                                 + (["key_rate"] if {"LOA", "LEA"} & set(products) else [])
                                 + (["usd_rub", "cny_rub"] if countries else [])))
    tags = {"okved_sections": [sec] if sec else [], "okved_codes": [str(row["MAINOKVED_CODE"])], "products": products,
            "trade_countries": countries, "regions": [row.get("REGION")] if row.get("REGION") else [],
            "size": derived["size_tier"], "ownership": derived["ownership"], "drivers": drivers}
    cp = _counterparties(cid, dataset_dir, prof)
    links = _links(cid, row, dataset_dir, prof)
    facts = _facts(cid, row, derived, tags, cp, links)
    ai = _ai_sections(facts) if llm else {}
    title = name or f"Компания {cid} — {SECTION_NAMES.get(sec or '', 'бизнес')}, {row.get('REGION')}"
    out.mkdir(parents=True, exist_ok=True)
    w = lambda n, o: (out / n).write_text(json.dumps(o, ensure_ascii=False, indent=2), encoding="utf-8")  # noqa: E731
    w("meta.json", {"name": title, "fictional_name": False, "imported_from_dataset": True, "llm_narrative": bool(ai)})
    w("raw.json", {"row": row, "dictionary": {}, "derived": derived})
    w("tags.json", tags)
    w("counterparties.json", cp)
    w("facts.json", facts)
    (out / "narrative.md").write_text(_narrative(title, row, derived, tags, cp, links, ai), encoding="utf-8")
    users_path = data_dir / "companies" / "users.yaml"
    users = yaml.safe_load(users_path.read_text(encoding="utf-8")) if users_path.exists() else {}
    users = users or {}
    users.setdefault(cid, [{"user_id": f"{cid}_u1", "name": "Генеральный директор", "role": "ceo"},
                           {"user_id": f"{cid}_u2", "name": "Финансовый директор", "role": "cfo"}])
    users_path.write_text(yaml.safe_dump(users, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return cid
