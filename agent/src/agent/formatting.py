"""Текстовое представление Digest / ChatAnswer (CLI, digest.md)."""
from __future__ import annotations

from .schemas import ChatAnswer, Claim, Digest

ORIGIN = {"news_fact": "новость", "alfa_view": "банк", "company_data": "компания", "model_inference": "AI"}


def _claims(title: str, claims: list[Claim]) -> list[str]:
    if not claims:
        return []
    out = [f"  {title}"]
    for c in claims:
        q = f" «{c.quote}»" if c.quote else ""
        out.append(f"    • [{ORIGIN[c.origin]}] {c.text}{q}  ({', '.join(c.refs)})")
    return out


def format_digest(d: Digest) -> str:
    lines = [f"Дайджест для {d.company_id} (роль: {d.user_role or '—'}), {d.generated_at:%Y-%m-%d %H:%M}"]
    if not d.items:
        lines.append("Важных событий нет.")
    for n, it in enumerate(d.items, 1):
        lines += [f"\n• {it.title}  [важность {it.importance:.2f}; источники: {', '.join(it.sources)}]"]
        lines += _claims("Что произошло", it.what_happened) + _claims("Последствия", it.consequences)
        lines += _claims("Позиция банка", it.bank_view) if it.bank_view else ["  Позиция банка: нет данных"]
        lines += ["  Действия"] + [f"    • {a}" for a in it.actions]
        lines += _claims("Почему важно вам", it.why_it_matters)
    if d.considered_but_skipped:
        lines += ["\nОтброшено:"] + [f"  - {s.source}: {s.reason}" for s in d.considered_but_skipped]
    if d.data_gaps:
        lines += ["\nНе хватило данных:"] + [f"  - {g}" for g in d.data_gaps]
    return "\n".join(lines + ["", d.disclaimer])


def format_answer(a: ChatAnswer) -> str:
    return "\n".join([a.text] + _claims("Основания", a.claims))
