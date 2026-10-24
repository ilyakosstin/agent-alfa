"""M7. Гибрид: вектор риска как префильтр и контекст + LLM-генератор + независимый LLM-верификатор.
1) код: вклад сюжета в компанию net(s) = Σ sens × shock; пул = 8 сюжетов с наибольшим ударом + 6 с наибольшим выигрышем
   (возможности берутся ОТДЕЛЬНЫМ пулом, как в insights_searching_ideaas.md §6);
2) strong: генератор получает профиль + вектор уязвимости + пул сюжетов с их векторными эффектами → до 5 пар;
3) judge (другая модель, qwen): каждая пара проверяется — цитаты, механизм, не «давление по фактору», значимость; слабые отбрасываются."""
import json
from concurrent.futures import ThreadPoolExecutor

from common.data import profile_text, story_line
from common.pairs import PAIR_SCHEMA, RULES, clean_pairs
from common.runner import main
from m4_risk_vectors.run import describe, effects

NAME = "m7_hybrid_vector_llm"
HARM, GAIN = 8, 6

GEN_SYSTEM = f"""Ты аналитик банка. Дан профиль компании с вектором уязвимости к факторам риска и пул новостных сюжетов, заранее отобранный
как наиболее значимый для неё (угрозы и возможности). У каждого сюжета указан эффект на компанию по факторам (effect = уязвимость × сдвиг
фактора; минус — удар, плюс — выигрыш). Найди до 5 пар сюжетов, которые вместе дают инсайт. Вектор — подсказка, а не ограничение:
берёшь пару, только если вместе сюжеты дают новый вывод.

{RULES}

Верни JSON строго по схеме:
{PAIR_SCHEMA}"""

VERIFY_SYSTEM = """Ты строгий ревьюер инсайтов. Дан профиль компании, два сюжета и черновик инсайта. Проверь:
(1) цитаты действительно подтверждают утверждения; (2) механизм опирается на реальные факты профиля; (3) это не давление на один фактор и не
пересказ одного сюжета; (4) вывод даёт новое знание и осмыслен для руководителя. Верни JSON {"keep": true|false, "score": 0..10, "problem": "если keep=false"}."""


def find_pairs(llm, b, stories, enriched, trace):
    by_id = {s["id"]: s for s in stories}
    net = {}
    for s in stories:
        e = effects(b, enriched.get(s["id"], {}).get("shock", {}))
        net[s["id"]] = (sum(v for v in e.values() if v < 0), sum(v for v in e.values() if v > 0))
    harm = [i for i, _ in sorted(net.items(), key=lambda kv: kv[1][0])[:HARM] if net[i][0] < 0]
    gain = [i for i, _ in sorted(net.items(), key=lambda kv: -kv[1][1])[:GAIN] if net[i][1] > 0 and i not in harm]
    pool = sorted(set(harm + gain))
    trace["pool"] = {"harm": harm, "gain": gain}
    listing = "\n".join(f"{story_line(by_id[i])}\n    Эффект на компанию: {describe(b, enriched[i]['shock']) or '—'}" for i in pool)
    raw = llm.json("strong", GEN_SYSTEM, f"ПРОФИЛЬ КОМПАНИИ\n{profile_text(b, with_sens=True)}\n\nПУЛ СЮЖЕТОВ\n{listing}\n\nНайди до 5 пар.",
                   tag="m7_gen")
    drafts = clean_pairs(raw, by_id, NAME, b["id"])
    trace["drafts"] = [p["pair"] for p in drafts]

    def review(p):
        a, c = p["pair"]
        user = (f"ПРОФИЛЬ\n{profile_text(b)}\n\nСЮЖЕТ A\n{story_line(by_id[a], True)}\n\nСЮЖЕТ B\n{story_line(by_id[c], True)}\n\n"
                f"ЧЕРНОВИК\n{json.dumps({k: p[k] for k in ('link_type', 'mechanism', 'insight', 'evidence')}, ensure_ascii=False)}")
        v = llm.json("judge", VERIFY_SYSTEM, user, tag="m7_review")
        p["review"] = v
        return p

    with ThreadPoolExecutor(4) as ex:
        reviewed = list(ex.map(review, drafts))
    trace["dropped"] = [[p["pair"], p["review"].get("problem")] for p in reviewed if not p["review"].get("keep")]
    kept = [p for p in reviewed if p["review"].get("keep")]
    return sorted(kept, key=lambda p: -float(p["review"].get("score", 0) or 0))[:5]


if __name__ == "__main__":
    main(NAME, find_pairs)
