"""M5. «От компании к новостям» (top-down): сначала сценарные гипотезы, потом поиск сюжетов под них.
1) strong (новостей НЕ видит): по профилю и вектору уязвимости — 8 гипотез вида «если случится событие типа X и одновременно
   событие типа Y, то для компании это значит Z» (слабые места, развилки решений, планы на 12 мес.);
2) fast: для каждой гипотезы — какие сюжеты подходят под слот X и слот Y;
3) strong: проверка найденных комбинаций, инсайт с цитатами."""
import json
from concurrent.futures import ThreadPoolExecutor

from common.data import profile_text, story_line
from common.runner import main
from common.verify import verify_pair

NAME = "m5_hypotheses"

HYP_SYSTEM = """Ты стратег-аналитик. По профилю компании и вектору её уязвимости к факторам риска придумай 8 сценарных гипотез о ПАРАХ событий,
которые вместе были бы особенно важны для этой компании, хотя по отдельности могут выглядеть никак не связанными
(ножницы издержек и спроса; риск + мера поддержки; закрытие одного рынка/канала + открытие другого; удар по конкурентам;
новое требование + помощь; дорогие деньги + рост спроса/планы).
Опирайся на её слабые места, статьи затрат, планы на 12 месяцев и каналы. Не называй конкретных новостей — только ТИПЫ событий.
Верни JSON {"hypotheses": [{"name": "...", "slot_a": "тип события A (1 предложение)", "slot_b": "тип события B (1 предложение)",
"link_type": "scissors|problem_solution|closed_opened|competitor_hit|requirement_support|financing_demand|cause_effect|other",
"why": "что это значило бы для компании"}]}"""

MATCH_SYSTEM = """Тебе дают гипотезу о паре типов событий и список реальных сюжетов. Найди сюжеты, подходящие под слот A и под слот B.
Верни JSON {"a": ["S..", ...до 2], "b": ["S..", ...до 2]}. Если для слота нет подходящих сюжетов — пустой список.
Подходит только сюжет, который действительно является событием описанного типа (а не просто на ту же тему)."""


def find_pairs(llm, b, stories, enriched, trace):
    by_id = {s["id"]: s for s in stories}
    hyps = llm.json("strong", HYP_SYSTEM, f"ПРОФИЛЬ\n{profile_text(b, with_sens=True)}", tag="m5_hyp")["hypotheses"]
    trace["hypotheses"] = hyps
    listing = "\n".join(story_line(s) for s in stories)

    def match(h):
        r = llm.json("fast", MATCH_SYSTEM, f"ГИПОТЕЗА: {json.dumps(h, ensure_ascii=False)}\n\nСЮЖЕТЫ\n{listing}", tag="m5_match")
        return h, [x for x in r.get("a", []) if x in by_id][:2], [x for x in r.get("b", []) if x in by_id][:2]

    with ThreadPoolExecutor(8) as ex:
        matched = list(ex.map(match, hyps))
    combos, seen = [], set()
    for h, A, B in matched:
        for a in A:
            for c in B:
                if a != c and frozenset((a, c)) not in seen:
                    seen.add(frozenset((a, c)))
                    combos.append((h, a, c))
    trace["matched"] = [[h["name"], a, c] for h, a, c in combos]

    def verify(x):
        h, a, c = x
        return verify_pair(llm, "strong", b, by_id[a], by_id[c], f"гипотеза «{h['name']}»: {h['why']}", by_id, NAME, with_sens=True, tag="m5_verify")

    with ThreadPoolExecutor(4) as ex:
        res = [p for p in ex.map(verify, combos[:12]) if p]
    return sorted(res, key=lambda p: -p["confidence"])[:5]


if __name__ == "__main__":
    main(NAME, find_pairs)
