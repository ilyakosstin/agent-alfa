"""Обогащение табличных данных графовыми признаками (задача 4): из графа платежей (`df_Uid_payment_hack.csv`)
и связей через физлиц (`df_Fid_Uid_link_hack.csv`) считаем для компании признаки, которых нет в одной строке
`df_Uid_data_hack.csv`, и переводим часть из них в теги-кандидаты tags_spec.json (с обоснованием и уверенностью —
финальное решение всё равно принимает агент, см. tag_agent.py).

Логика подсчёта контрагентов и связей по физлицам повторяет agent/src/agent/company_import.py
(_counterparties, _links) — тот же принцип, здесь переоформлен как отдельный переиспользуемый модуль
и дополнен явным переводом признаков в теги (чего в company_import.py нет).
"""
from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_FILES = {"companies": "df_Uid_data_hack.csv", "payments": "df_Uid_payment_hack.csv", "people": "df_Fid_Uid_link_hack.csv"}


def _section(code: str) -> str | None:
    okved = json.loads((ROOT / "okved.json").read_text("utf-8"))
    divs = {d["code"]: d["section"] for d in okved["divisions"]}
    try:
        div = str(code)[:2]
    except (TypeError, ValueError):
        return None
    return divs.get(div)


@lru_cache(maxsize=1)
def _section_map() -> dict[str, str]:
    okved = json.loads((ROOT / "okved.json").read_text("utf-8"))
    return {d["code"]: d["section"] for d in okved["divisions"]}


@lru_cache(maxsize=4)
def load_companies_index(dataset_dir: str) -> dict[str, dict]:
    """SYNTHETIC_U -> компактная запись (нужные для графовых признаков поля), в памяти (~85k строк — не проблема)."""
    out: dict[str, dict] = {}
    path = Path(dataset_dir) / DATA_FILES["companies"]
    with path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter=";"):
            cid = row["SYNTHETIC_U"]
            if cid in out:
                continue
            out[cid] = {"MAINOKVED_CODE": row.get("MAINOKVED_CODE"), "GROUP_ID": row.get("GROUP_ID"),
                       "FTS_FLAG": row.get("FTS_FLAG"), "REVENUE_COMPANY": row.get("REVENUE_COMPANY")}
    return out


@dataclass
class CounterpartyFeatures:
    n_suppliers: int = 0
    n_buyers: int = 0
    suppliers_by_section: dict[str, float] = field(default_factory=dict)   # доля платёжного оборота по разделам ОКВЭД
    buyers_by_section: dict[str, float] = field(default_factory=dict)
    top_counterparty_share: float = 0.0          # доля крупнейшего контрагента в обороте (0..1)
    share_counterparties_with_fts: float = 0.0    # доля контрагентов (по числу), у которых FTS_FLAG=1
    profile_coverage: float = 0.0                 # доля контрагентов, чей профиль нашёлся в companies-таблице


def counterparty_features(cid: str, dataset_dir: str | Path, companies_index: dict[str, dict] | None = None) -> CounterpartyFeatures:
    prof = companies_index or load_companies_index(str(dataset_dir))
    sections = _section_map()
    sup: Counter = Counter()
    buy: Counter = Counter()
    with (Path(dataset_dir) / DATA_FILES["payments"]).open(encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter=";"):
            payer, ben = row["PAYER"], row["BENEFICIARY"]
            if payer == ben or cid not in (payer, ben):
                continue
            amt = float(row["PAY_AMT"] or 0)
            if payer == cid:
                sup[ben] += amt
            else:
                buy[payer] += amt

    def by_section(c: Counter) -> dict[str, float]:
        total = sum(c.values())
        if not total:
            return {}
        agg: Counter = Counter()
        for u, amt in c.items():
            sec = sections.get(str(prof[u]["MAINOKVED_CODE"])[:2]) if u in prof and prof[u].get("MAINOKVED_CODE") else None
            if sec:
                agg[sec] += amt
        return {k: round(v / total, 4) for k, v in agg.most_common()}

    allc = sup + buy
    total = sum(allc.values())
    known = [u for u in allc if u in prof]
    return CounterpartyFeatures(
        n_suppliers=len(sup), n_buyers=len(buy),
        suppliers_by_section=by_section(sup), buyers_by_section=by_section(buy),
        top_counterparty_share=round(max(allc.values()) / total, 4) if total else 0.0,
        share_counterparties_with_fts=round(sum(1 for u in known if prof[u].get("FTS_FLAG") in ("1", "1.0", 1)) / len(allc), 4) if allc else 0.0,
        profile_coverage=round(len(known) / len(allc), 4) if allc else 0.0,
    )


@dataclass
class LinkFeatures:
    group_size: int = 0                            # сколько ещё компаний в той же группе (GROUP_ID)
    group_sections: dict[str, int] = field(default_factory=dict)
    linked_by_people: int = 0                       # сколько компаний связано через общих физлиц
    linked_sections: dict[str, int] = field(default_factory=dict)


def link_features(cid: str, dataset_dir: str | Path, companies_index: dict[str, dict] | None = None) -> LinkFeatures:
    prof = companies_index or load_companies_index(str(dataset_dir))
    sections = _section_map()
    row = prof.get(cid, {})
    group = [u for u, r in prof.items() if row.get("GROUP_ID") and r.get("GROUP_ID") == row.get("GROUP_ID") and u != cid]
    linked: set[str] = set()
    people_file = Path(dataset_dir) / DATA_FILES["people"]
    if people_file.exists():
        by_person: dict[str, set[str]] = defaultdict(set)
        with people_file.open(encoding="utf-8") as f:
            for r in csv.DictReader(f, delimiter=";"):
                by_person[r["SYNTHETIC_F"]].add(r["SYNTHETIC_U"])
        for comps in by_person.values():
            if cid in comps:
                linked |= comps - {cid}

    def secs(ids) -> dict[str, int]:
        c = Counter()
        for u in ids:
            r = prof.get(u)
            if r and r.get("MAINOKVED_CODE"):
                s = sections.get(str(r["MAINOKVED_CODE"])[:2])
                if s:
                    c[s] += 1
        return dict(c.most_common(3))

    return LinkFeatures(group_size=len(group), group_sections=secs(group),
                        linked_by_people=len(linked), linked_sections=secs(linked))


# --- перевод графовых признаков в теги-кандидаты tags_spec --------------------------------------------------

@dataclass
class TagHint:
    tag: str                 # facet.CODE или "special:<текст>"
    confidence: str          # "high" | "medium" | "low"
    evidence: str


def graph_tag_hints(cp: CounterpartyFeatures, lf: LinkFeatures) -> list[TagHint]:
    hints: list[TagHint] = []
    if lf.group_size > 0:
        hints.append(TagHint("scale_group.GROUP_MEMBER", "high",
                             f"GROUP_ID совпадает ещё с {lf.group_size} компаниями в данных"))
    if cp.top_counterparty_share >= 0.5 and (cp.n_suppliers + cp.n_buyers) >= 2:
        hints.append(TagHint("supply_chain.SINGLE_SUPPLIER_DEPENDENT", "medium",
                             f"крупнейший контрагент даёт {cp.top_counterparty_share:.0%} платёжного оборота "
                             f"(направление — поставщик или покупатель — не различить по платежам, нужна проверка)"))
    if cp.share_counterparties_with_fts >= 0.3 and (cp.n_suppliers + cp.n_buyers) >= 2:
        hints.append(TagHint("special:значительная доля контрагентов ведёт внешнеэкономическую деятельность", "low",
                             f"{cp.share_counterparties_with_fts:.0%} контрагентов по платежам отмечены в базе ФТС — "
                             f"компания может быть косвенно подвержена валютным/санкционным рискам через цепочку поставок"))
    if lf.linked_by_people >= 3:
        hints.append(TagHint("special:совладельцы связаны с несколькими компаниями отрасли", "low",
                             f"через общих физлиц связана ещё с {lf.linked_by_people} компаниями — возможна "
                             f"неформальная бизнес-группа шире, чем GROUP_ID"))
    return hints


def company_graph_profile(cid: str, dataset_dir: str | Path) -> dict:
    """Всё вместе — то, что agent передаёт в tag_agent.py как graph_features."""
    idx = load_companies_index(str(dataset_dir))
    cp = counterparty_features(cid, dataset_dir, idx)
    lf = link_features(cid, dataset_dir, idx)
    hints = graph_tag_hints(cp, lf)
    return {"counterparties": cp.__dict__, "links": lf.__dict__,
           "tag_hints": [h.__dict__ for h in hints]}


if __name__ == "__main__":
    import sys
    dataset_dir = sys.argv[2] if len(sys.argv) > 2 else str(ROOT.parent / "data")
    cid = sys.argv[1] if len(sys.argv) > 1 else None
    if not cid:
        raise SystemExit("usage: python graph_features.py <SYNTHETIC_U> [dataset_dir]")
    print(json.dumps(company_graph_profile(cid, dataset_dir), ensure_ascii=False, indent=1))
