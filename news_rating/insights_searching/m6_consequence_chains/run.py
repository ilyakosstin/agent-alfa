"""M6. Цепочки последствий (story-first, не зависит от компании): граф «сюжет → его последствия → другие сюжеты».
1) fast (1 вызов на сюжет, ОДИН раз для всех компаний): 3 последствия второго порядка — кто и как задет дальше по цепочке;
2) strong (1 вызов на весь набор): связи A→B — последствие одного является причиной/условием другого или сходятся на одном игроке;
3) strong (1 вызов на компанию): из общего списка связей выбрать значимые для компании и написать инсайты с цитатами."""
import json
from concurrent.futures import ThreadPoolExecutor

from common.data import profile_text, story_line
from common.pairs import PAIR_SCHEMA, RULES, clean_pairs
from common.runner import main

NAME = "m6_consequence_chains"
_CACHE: dict = {}

CONS_SYSTEM = """По новостному сюжету перечисли 3 вероятных последствия второго порядка (не пересказ сюжета): какие отрасли, группы компаний
или рынки будут задеты дальше по цепочке и как (издержки, спрос, финансирование, регулирование, рынки сбыта и поставки, конкуренция, кадры).
Верни JSON {"consequences": [{"who": "кто задет", "effect": "как", "direction": "negative|positive|mixed"}]}."""

LINK_SYSTEM = """Тебе дают список новостных сюжетов вместе с их возможными последствиями. Найди пары сюжетов (A, B), между которыми есть
содержательная связь: последствие одного является причиной или условием другого, либо последствия обоих сходятся на одном и том же
игроке/рынке/решении (но НЕ просто одна тема). Это общий граф без привязки к конкретной компании.
Верни JSON {"links": [{"a": "S..", "b": "S..", "relation": "cause_effect|convergence|substitution|offset", "text": "в чём связь (1-2 предложения)"}]}.
Не более 30 самых содержательных связей. Исключай пары, где оба сюжета просто про один и тот же фактор в одну сторону."""

SELECT_SYSTEM = f"""Ты аналитик банка. Дан профиль компании, список связей между новостными сюжетами (общий граф, не персонализирован)
и тексты этих сюжетов. Выбери до 5 связей, которые для ЭТОЙ компании дают инсайт, и сформулируй его. Можно также предложить пару из
сюжетов списка, если вывод для компании очевиден, а в графе его нет.

{RULES}

Верни JSON строго по схеме:
{PAIR_SCHEMA}"""


def shared_graph(llm, stories):
    if "g" in _CACHE:
        return _CACHE["g"]

    def cons(s):
        return s["id"], llm.json("fast", CONS_SYSTEM, story_line(s), tag="m6_cons")["consequences"]

    with ThreadPoolExecutor(8) as ex:
        cons_map = dict(ex.map(cons, stories))
    listing = "\n".join(f"{story_line(s)}\n    Последствия: " + "; ".join(f"{c['who']} — {c['effect']} ({c['direction']})" for c in cons_map[s['id']])
                        for s in stories)
    links = llm.json("strong", LINK_SYSTEM, listing, tag="m6_links")["links"]
    _CACHE["g"] = (cons_map, links)
    return _CACHE["g"]


def find_pairs(llm, b, stories, enriched, trace):
    by_id = {s["id"]: s for s in stories}
    cons_map, links = shared_graph(llm, stories)
    links = [l for l in links if l.get("a") in by_id and l.get("b") in by_id and l["a"] != l["b"]]
    trace["n_links"] = len(links)
    trace["links"] = links
    used = sorted({x for l in links for x in (l["a"], l["b"])})
    user = (f"ПРОФИЛЬ КОМПАНИИ\n{profile_text(b)}\n\nСВЯЗИ (общий граф)\n"
            + "\n".join(f"- {l['a']} ↔ {l['b']} [{l.get('relation')}]: {l.get('text')}" for l in links)
            + "\n\nТЕКСТЫ СЮЖЕТОВ\n" + "\n".join(story_line(by_id[i], full=True) for i in used) + "\n\nВыбери до 5 пар.")
    raw = llm.json("strong", SELECT_SYSTEM, user, tag="m6_select")
    return clean_pairs(raw, by_id, NAME, b["id"])


if __name__ == "__main__":
    main(NAME, find_pairs)
