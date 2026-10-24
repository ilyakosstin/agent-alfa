"""M1. «LLM как генератор»: профиль компании + список всех сюжетов в одном запросе → до 5 пар (insights_searching_ideaas.md §6).
Один вызов на компанию. Вектор уязвимости НЕ используется — это базовая линия и точка отсчёта для M7."""
from common.data import profile_text, story_line
from common.pairs import PAIR_SCHEMA, RULES, clean_pairs
from common.runner import main

NAME = "m1_llm_generator"
SYSTEM = f"""Ты аналитик банка. Из списка новостных сюжетов найди для данной компании до 5 пар сюжетов, которые вместе дают важный инсайт.

{RULES}

Верни JSON строго по схеме:
{PAIR_SCHEMA}"""


def find_pairs(llm, b, stories, enriched, trace):
    user = (f"ПРОФИЛЬ КОМПАНИИ\n{profile_text(b)}\n\nСЮЖЕТЫ ЗА ПОСЛЕДНИЕ 2 НЕДЕЛИ (сегодня 2026-10-24)\n"
            + "\n".join(story_line(s) for s in stories) + "\n\nНайди до 5 лучших пар.")
    raw = llm.json("strong", SYSTEM, user, tag="m1")
    return clean_pairs(raw, {s["id"]: s for s in stories}, NAME, b["id"])


if __name__ == "__main__":
    main(NAME, find_pairs)
