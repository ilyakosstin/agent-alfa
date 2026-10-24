"""Формат пары-инсайта, проверка цитат и общий блок правил для промптов."""
from __future__ import annotations

import re
import unicodedata

LINK_TYPES = ("scissors", "problem_solution", "closed_opened", "competitor_hit", "requirement_support",
              "financing_demand", "cause_effect", "other")

PAIR_SCHEMA = """{
  "pairs": [
    {
      "story_a": "S..", "story_b": "S..",
      "link_type": "scissors | problem_solution | closed_opened | competitor_hit | requirement_support | financing_demand | cause_effect | other",
      "mechanism": "как два события вместе влияют на эту компанию (2-3 предложения, с привязкой к её фактам: доли, кредиты, планы)",
      "insight": "вывод для руководителя: что это значит и что стоит сделать (1-2 предложения)",
      "evidence": [{"story_id": "S..", "quote": "дословная цитата из текста этого сюжета"},
                   {"story_id": "S..", "quote": "дословная цитата из текста этого сюжета"}],
      "confidence": 0.0
    }
  ]
}"""

RULES = """Правила поиска инсайтов:
1. Инсайт — это ПАРА сюжетов (ровно два, не три и не больше). Сюжет = одно событие, описанное несколькими статьями.
2. Два события могут быть никак не связаны друг с другом вне контекста. Связь возникает через бизнес-модель ЭТОЙ компании:
   вместе они дают вывод, которого нет ни в одном по отдельности.
3. НЕ является парой: два события, бьющие по одному и тому же фактору в одну сторону (это «давление по фактору»), и пара,
   где одно событие просто повторяет или уточняет другое. Нужен новый вывод.
4. Типы связи: scissors (издержки растут + выручка/спрос падает, либо два давления с разных сторон), problem_solution (риск +
   программа/мера, которая его закрывает), closed_opened (канал/рынок/поставщик закрылся + другой открылся), competitor_hit
   (удар по конкурентам + возможность для компании), requirement_support (новое требование + поддержка или спрос),
   financing_demand (стоимость денег + изменение спроса/планы роста), cause_effect (одно — причина или условие другого), other.
5. Каждый вывод подкрепляй дословными цитатами из текстов именно тех сюжетов, которые в паре. Не придумывай фактов, которых
   нет в сюжетах или профиле. Если вывод — твоё предположение, так и скажи в mechanism («вероятно»).
6. Лучше меньше, но точнее: если убедительной пары нет, верни пустой список. Не предлагай пару ради количества.
7. Один и тот же сюжет можно использовать в разных парах, но не повторяй одну пару."""


def norm(t: str) -> str:
    t = unicodedata.normalize("NFKC", t or "").lower().replace("ё", "е")
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]+", " ", t)).strip()


def quote_grounded(quote: str, corpus: str) -> bool:
    q = norm(quote)
    return len(q) >= 12 and q in norm(corpus)


def clean_pairs(raw: dict | list, stories_by_id: dict, method: str, business_id: str, max_pairs: int = 5) -> list[dict]:
    """Нормализация ответа LLM: валидные id, a≠b, без дублей, проверка цитат (grounded)."""
    items = raw.get("pairs", []) if isinstance(raw, dict) else raw
    out, seen = [], set()
    for it in items or []:
        a, b = str(it.get("story_a", "")).strip(), str(it.get("story_b", "")).strip()
        if a not in stories_by_id or b not in stories_by_id or a == b:
            continue
        key = frozenset((a, b))
        if key in seen:
            continue
        seen.add(key)
        ev = []
        for e in it.get("evidence") or []:
            sid = str(e.get("story_id", "")).strip()
            ok = sid in (a, b) and quote_grounded(str(e.get("quote", "")), _corpus(stories_by_id[sid]))
            ev.append({"story_id": sid, "quote": e.get("quote", ""), "grounded": ok})
        out.append({"business": business_id, "method": method, "pair": sorted((a, b)),
                    "link_type": it.get("link_type", "other"), "mechanism": it.get("mechanism", ""),
                    "insight": it.get("insight", ""), "evidence": ev,
                    "confidence": _f(it.get("confidence"))})
    out.sort(key=lambda p: -p["confidence"])
    return out[:max_pairs]


def _corpus(s: dict) -> str:
    return " ".join([s["title"], s["summary"], *[a["text"] for a in s["articles"]]])


def _f(x) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0
