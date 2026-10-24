"""M2. Пул релевантных сюжетов + полный перебор пар + LLM-судья.
1) fast: оценка релевантности каждого сюжета компании (0-3), берём топ-14 (пул);
2) fast: для каждой пары пула (91 пара) — «есть ли инсайт» со скором 0-10;
3) strong: топ-6 пар по скору — проверка и написание инсайта с цитатами."""
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations

from common.data import profile_text, story_line
from common.runner import main
from common.verify import verify_pair

NAME = "m2_pairwise_judge"
POOL, TOP = 14, 6

REL_SYSTEM = """Оцени, насколько каждый сюжет важен для компании (прямо или через её клиентов, поставщиков, конкурентов,
регуляторику, планы): 0 — не касается, 1 — слабо, 2 — заметно, 3 — сильно (угроза или возможность).
Верни JSON {"scores": {"S01": 0..3, ...}} для ВСЕХ сюжетов."""

PAIR_SYSTEM = """Ты оцениваешь пару новостных сюжетов для компании. Есть ли у пары ВМЕСТЕ вывод, которого нет в каждом по отдельности
(например: издержки растут и спрос падает; риск и мера поддержки; рынок закрылся и открылся другой; конкурентов задело, а компанию нет;
деньги дорожают, а спрос растёт)? Два события про один и тот же фактор в одну сторону — не инсайт.
Верни JSON {"score": 0..10, "link_type": "...", "mechanism": "1-2 предложения"}. 0 — связи для компании нет."""


def find_pairs(llm, b, stories, enriched, trace):
    by_id = {s["id"]: s for s in stories}
    rel = llm.json("fast", REL_SYSTEM, f"ПРОФИЛЬ\n{profile_text(b)}\n\nСЮЖЕТЫ\n" + "\n".join(story_line(s) for s in stories),
                   tag="m2_rel")["scores"]
    pool = sorted(stories, key=lambda s: (-int(rel.get(s["id"], 0)), s["id"]))[:POOL]
    trace["pool"] = [s["id"] for s in pool]

    def judge(ab):
        a, c = ab
        out = llm.json("fast", PAIR_SYSTEM, f"ПРОФИЛЬ\n{profile_text(b)}\n\nСЮЖЕТ A\n{story_line(a)}\n\nСЮЖЕТ B\n{story_line(c)}",
                       tag="m2_pair")
        return a["id"], c["id"], float(out.get("score", 0) or 0), out.get("link_type", ""), out.get("mechanism", "")

    with ThreadPoolExecutor(8) as ex:
        scored = sorted(ex.map(judge, combinations(pool, 2)), key=lambda x: -x[2])
    trace["pair_scores_top"] = [list(x) for x in scored[:15]]
    cands = scored[:TOP]

    def verify(c):
        return verify_pair(llm, "strong", b, by_id[c[0]], by_id[c[1]], f"{c[3]}: {c[4]} (скор {c[2]})", by_id, NAME, tag="m2_verify")

    with ThreadPoolExecutor(4) as ex:
        res = [p for p in ex.map(verify, cands) if p]
    return sorted(res, key=lambda p: -p["confidence"])[:5]


if __name__ == "__main__":
    main(NAME, find_pairs)
