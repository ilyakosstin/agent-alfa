"""Общий шаг «проверить кандидата-пару и написать инсайт с цитатами» (используется методами M2–M5)."""
from __future__ import annotations

from .data import profile_text, story_line
from .llm import Llm
from .pairs import PAIR_SCHEMA, RULES, clean_pairs

VERIFY_SYSTEM = f"""Ты аналитик банка, который готовит для руководителя компании короткие инсайты на основе новостей.
Тебе дают профиль компании и ОДНУ пару новостных сюжетов-кандидатов. Реши, даёт ли эта пара вместе (с учётом профиля компании) вывод,
которого нет в каждом сюжете по отдельности и который важен именно для этой компании.

{RULES}

Верни JSON: {{"verdict": "insight" | "no_insight", "why_not": "если no_insight — одной фразой", "pairs": [одна пара по схеме ниже, если insight]}}
Схема пары: {PAIR_SCHEMA}"""


def verify_pair(llm: Llm, role: str, business: dict, a: dict, b: dict, hint: str, stories_by_id: dict, method: str,
                with_sens: bool = False, tag: str = "verify") -> dict | None:
    user = (f"ПРОФИЛЬ КОМПАНИИ\n{profile_text(business, with_sens)}\n\nСЮЖЕТ A\n{story_line(a, full=True)}\n\n"
            f"СЮЖЕТ B\n{story_line(b, full=True)}\n\n"
            f"{('ПОДСКАЗКА ОТ ШАГА ОТБОРА КАНДИДАТОВ (может быть неверной): ' + hint) if hint else ''}\n"
            "Проверь пару и верни JSON.")
    out = llm.json(role, VERIFY_SYSTEM, user, tag=tag)
    if out.get("verdict") != "insight":
        return None
    got = clean_pairs(out, stories_by_id, method, business["id"], max_pairs=1)
    if not got or set(got[0]["pair"]) != {a["id"], b["id"]}:
        return None
    return got[0]
