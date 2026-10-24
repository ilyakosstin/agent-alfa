"""M3. Разметка по частям бизнеса + детерминированные шаблоны пар (insights_searching_ideaas.md §6 «Пары без явной связи»).
1) strong (1 вызов на компанию): для каждого сюжета — какая часть бизнеса затронута, в какую сторону, насколько сильно;
2) код: перебор пар по таблице шаблонов (ножницы, проблема+решение, закрылось/открылось, конкурент, требование+поддержка,
   финансирование+спрос) → ранжирование кандидатов;
3) strong: проверка топ-8 кандидатов, написание инсайта с цитатами."""
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations

from common.data import profile_text, story_line
from common.runner import main
from common.verify import verify_pair

NAME = "m3_business_parts"
TOP = 8
PARTS = ["costs", "demand", "financing", "staff", "regulation", "supply_markets", "competitors", "support"]

TAG_SYSTEM = f"""Ты размечаешь, КАК каждый новостной сюжет затрагивает конкретную компанию. Части бизнеса: {PARTS}
(costs — закупки и издержки; demand — продажи и спрос клиентов; financing — стоимость и доступность денег; staff — персонал;
regulation — требования и ограничения регулятора; supply_markets — поставщики, логистика, рынки сбыта и каналы;
competitors — события у конкурентов; support — программы поддержки, субсидии, льготы).
Верни JSON {{"tags": [{{"id": "S01", "parts": [{{"part": "...", "effect": "neg" | "pos", "strength": 1..3}}], "mitigates": ["staff", ...]}}]}}
для ВСЕХ сюжетов. effect — для ЭТОЙ компании (neg вредит, pos помогает). Для сюжета, не касающегося компании, parts = [].
mitigates — какие части бизнеса сюжет может «лечить» (например, субсидия закрывает проблему издержек или персонала), иначе []."""

# (шаблон, тип связи, условие)
def _has(t, part, effect, k=1):
    return any(p["part"] == part and p["effect"] == effect and p["strength"] >= k for p in t["parts"])


def templates(A, B):
    """Возвращает список (link_type, вес) для упорядоченной пары тегов (A, B)."""
    out = []
    neg_cost = lambda t: _has(t, "costs", "neg", 2) or _has(t, "staff", "neg", 2)
    if neg_cost(A) and _has(B, "demand", "neg", 2):
        out.append(("scissors", 1.0))
    if _has(A, "costs", "neg", 2) and _has(B, "staff", "neg", 2):
        out.append(("scissors", 0.8))
    for part in ("costs", "staff", "regulation", "financing"):
        if _has(A, part, "neg", 2) and (part in B["mitigates"] or _has(B, "support", "pos", 2)):
            out.append(("problem_solution", 1.0))
    if _has(A, "supply_markets", "neg", 2) and _has(B, "supply_markets", "pos", 2):
        out.append(("closed_opened", 1.0))
    if _has(A, "competitors", "pos", 2) and (_has(B, "demand", "pos", 2) or _has(B, "support", "pos", 2)):
        out.append(("competitor_hit", 1.0))
    if _has(A, "regulation", "neg", 2) and (_has(B, "support", "pos", 1) or _has(B, "demand", "pos", 2)):
        out.append(("requirement_support", 0.9))
    if _has(A, "financing", "neg", 2) and _has(B, "demand", "pos", 2):
        out.append(("financing_demand", 1.0))
    if _has(A, "demand", "neg", 2) and _has(B, "demand", "pos", 2):
        out.append(("demand_shift", 0.9))
    return out


def find_pairs(llm, b, stories, enriched, trace):
    by_id = {s["id"]: s for s in stories}
    tags = llm.json("strong", TAG_SYSTEM, f"ПРОФИЛЬ\n{profile_text(b)}\n\nСЮЖЕТЫ\n" + "\n".join(story_line(s) for s in stories),
                    tag="m3_tag")["tags"]
    T = {t["id"]: {"parts": [p for p in t.get("parts", []) if p.get("part") in PARTS and p.get("effect") in ("pos", "neg")],
                   "mitigates": t.get("mitigates", [])} for t in tags if t.get("id") in by_id}
    for t in T.values():
        for p in t["parts"]:
            p["strength"] = int(p.get("strength", 1))
    trace["tags"] = {k: v for k, v in T.items() if v["parts"]}
    cands = {}
    for a, c in combinations(sorted(T), 2):
        for x, y in ((a, c), (c, a)):
            for lt, w in templates(T[x], T[y]):
                s = w * min(max(p["strength"] for p in T[x]["parts"]), max(p["strength"] for p in T[y]["parts"]))
                key = frozenset((x, y))
                if key not in cands or s > cands[key][0]:
                    cands[key] = (s, lt, x, y)
    ranked = sorted(cands.values(), key=lambda v: (-v[0], v[2], v[3]))
    trace["candidates"] = [list(r) for r in ranked[:25]]
    trace["n_candidates"] = len(ranked)

    def verify(c):
        return verify_pair(llm, "strong", b, by_id[c[2]], by_id[c[3]], f"шаблон {c[1]}", by_id, NAME, tag="m3_verify")

    with ThreadPoolExecutor(4) as ex:
        res = [p for p in ex.map(verify, ranked[:TOP]) if p]
    return sorted(res, key=lambda p: -p["confidence"])[:5]


if __name__ == "__main__":
    main(NAME, find_pairs)
