"""Метаданные карточек новостей для главной: иконка, тезис (до 8 слов) и короткая подсказка «что сделать / на что обратить внимание».

Считаются заранее, при сборке дайджеста, одним вызовом дешёвой модели (`models.helper`) на все пункты сразу.
Без модели (заглушка, нет ключа, ошибка) — детерминированный запасной вариант из текста самого пункта.
"""
from __future__ import annotations

import re

from pydantic import BaseModel, Field
from pydantic_ai import Agent

from .log import log
from .schemas import Card, Insight

ICONS = ["logistics", "ship", "bank", "chart", "currency", "shield", "factory", "world", "fuel", "people", "law", "news"]
MAX_WORDS = 8

_KEYWORDS: list[tuple[str, str]] = [
    (r"ставк|кредит|лизинг|рефинанс|заём|займ|финансирован|долг", "bank"),
    (r"курс|юан|доллар|евро|валют|рубл", "currency"),
    (r"логист|перевоз|достав|фрахт|контейнер|порт|жд|железнодорож", "logistics"),
    (r"санкц|пошлин|импорт|экспорт|вэд|эмбарго|китай|турци", "world"),
    (r"нефт|газ|топлив|энерг|электро", "fuel"),
    (r"закон|регулир|налог|штраф|требовани|цб |центробанк|минфин", "law"),
    (r"спрос|рынок|продаж|цен[аыуе]|рост|падени|индекс", "chart"),
    (r"рабоч|кадр|зарплат|персонал|занятост", "people"),
    (r"производ|завод|выпуск|сырь|стро", "factory"),
    (r"риск|кибер|мошенни|безопасн|угроз", "shield"),
]


class CardOut(BaseModel):
    icon: str = Field(description=f"Одно из: {', '.join(ICONS)}")
    headline: str = Field(description="Тезис новости для руководителя, не больше 8 слов, без точки в конце")
    hint: str = Field(description="Подсказка снизу: что сделать или на что обратить внимание; до 8 слов, "
                                  "формулировка вопроса без вопросительного знака (например «Что проверить в расходах на поставки»)")


class CardsOut(BaseModel):
    cards: list[CardOut]


SYSTEM = (
    "Ты готовишь карточки новостей для главного экрана интернет-банка для руководителя компании. "
    "Для каждого пункта дай иконку из списка, тезис (до 8 слов, суть для ЭТОЙ компании, а не заголовок новости) "
    "и короткую подсказку (до 8 слов: что проверить, на что обратить внимание, что сделать; без вопросительного знака). "
    "Не выдумывай фактов: используй только текст пункта. Верни ровно столько карточек, сколько пунктов, в том же порядке."
)


_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]+")


def _words(text: str, limit: int = MAX_WORDS) -> str:
    text = _EMOJI.sub("", text or "")                          # иконка карточки отдельная: эмодзи в тексте не нужны
    text = re.sub(r"[*`]+|__", "", text)                       # карточка — простой текст: разметку модели убираем
    ws = re.sub(r"\s+", " ", text).strip().rstrip(".!?…;:,").split(" ")
    out = " ".join(ws[:limit]).strip()
    return out + ("…" if len(ws) > limit else "") if out else ""


def pick_icon(text: str) -> str:
    low = text.lower()
    for pat, icon in _KEYWORDS:
        if re.search(pat, low):
            return icon
    return "news"


def _item_text(it: Insight) -> str:
    return " ".join([it.title, *(c.text for c in it.consequences[:2]), *(c.text for c in it.why_it_matters[:1]), *it.actions[:2]])


def fallback_card(it: Insight) -> Card:
    hint = it.actions[0] if it.actions else "На что обратить внимание в вашем бизнесе"
    return Card(icon=pick_icon(it.title) if pick_icon(it.title) != "news" else pick_icon(_item_text(it)), headline=_words(it.title), hint=_words(hint))


def _clean(out: CardOut, it: Insight) -> Card:
    fb = fallback_card(it)
    return Card(icon=out.icon if out.icon in ICONS else fb.icon,
                headline=_words(out.headline) or fb.headline, hint=_words(out.hint) or fb.hint)


def make_cards(items: list[Insight], model=None) -> tuple[list[Card], object | None]:
    """Карточки для пунктов дайджеста. Возвращает (карточки, usage модели или None, если модель не вызывалась)."""
    if not items:
        return [], None
    if model is None:
        return [fallback_card(it) for it in items], None
    prompt = "\n\n".join(f"Пункт {i + 1}.\nНовость: {it.title}\nПочему важно: " +
                         " ".join(c.text for c in it.why_it_matters[:2]) + "\nПоследствия: " +
                         " ".join(c.text for c in it.consequences[:2]) + "\nДействия: " + "; ".join(it.actions[:3])
                         for i, it in enumerate(items))
    try:
        res = Agent(model, output_type=CardsOut, system_prompt=SYSTEM, retries=2).run_sync(prompt)
        outs = res.output.cards
        if len(outs) != len(items):
            raise ValueError(f"карточек {len(outs)}, пунктов {len(items)}")
        return [_clean(o, it) for o, it in zip(outs, items)], res.usage
    except Exception as e:                                     # карточки — украшение, не повод ронять прогон
        if len(items) > 1:                                     # модель сбилась на большой пачке — делим пополам
            mid = len(items) // 2
            (left, u1), (right, u2) = make_cards(items[:mid], model), make_cards(items[mid:], model)
            return left + right, u1 or u2
        log.warning("карточки новостей: модель не справилась (%s: %s), запасной вариант", type(e).__name__, e)
        return [fallback_card(it) for it in items], None


def ensure_cards(raw: dict) -> dict:
    """Дополняет карточками пункты без них (старые дайджесты) прямо в JSON: запасной вариант без модели, формат пункта не проверяем."""
    for it in raw.get("items", []):
        if it.get("card"):
            c = it["card"]
            c["headline"], c["hint"] = _words(c.get("headline", "")), _words(c.get("hint", ""))
            continue
        try:
            it["card"] = fallback_card(Insight.model_validate(it)).model_dump()
        except Exception:                                      # дайджест старой схемы: хотя бы тезис из заголовка
            title = it.get("title", "")
            it["card"] = {"icon": pick_icon(title), "headline": _words(title), "hint": "На что обратить внимание в вашем бизнесе"}
    return raw
