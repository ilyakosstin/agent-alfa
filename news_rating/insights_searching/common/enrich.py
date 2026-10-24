"""Общий шаг: вектор шока для каждого сюжета (analysis/04 §5.1). Результат кэшируется в mock_data/stories_enriched.json.
Один вызов на сюжет, не зависит от компании. Нужен методам, использующим векторы (M4, M7)."""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

from .data import MOCK, load_stories, story_line
from .factors import FACTORS, taxonomy_text
from .llm import Llm

SYSTEM = f"""Ты размечаешь новостные сюжеты по таксономии факторов риска для российского бизнеса.
Верни JSON: {{"shock": [{{"factor": "КОД", "direction": 1 | -1, "magnitude": 1..4, "certainty": 0.3 | 0.6 | 0.9 | 1.0, "quote": "дословная цитата"}}]}}
Только значимые (ненулевые) факторы, обычно 1-4. direction: +1 если фактор в сюжете РАСТЁТ в смысле «↑ означает» из таксономии, −1 если ослабевает.
magnitude: 1 фон, 2 заметное, 3 сильное, 4 экстремальное. certainty: 1.0 свершившийся факт, 0.9 официальное решение с датой,
0.6 прогноз или заявление, 0.3 слух. Коды — строго из списка.

Таксономия:
{taxonomy_text()}"""


def enrich(llm: Llm) -> dict:
    stories = load_stories()

    def one(s):
        out = llm.json("strong", SYSTEM, story_line(s, full=True), tag="enrich")
        rows = [r for r in out.get("shock", []) if r.get("factor") in FACTORS]
        for r in rows:
            r["shock"] = r["direction"] * (float(r["magnitude"]) / 4) * float(r["certainty"])
        return s["id"], {"shock": {r["factor"]: r for r in rows}}

    with ThreadPoolExecutor(8) as ex:
        res = dict(ex.map(one, stories))
    (MOCK / "stories_enriched.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), "utf-8")
    return res


if __name__ == "__main__":
    llm = Llm("enrich")
    r = enrich(llm)
    for sid, v in r.items():
        print(sid, {k: round(x["shock"], 2) for k, x in v["shock"].items()})
    print(llm.summary())
