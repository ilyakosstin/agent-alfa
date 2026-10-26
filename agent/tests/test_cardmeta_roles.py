from agent.cardmeta import ICONS, MAX_WORDS, fallback_card, make_cards, pick_icon
from agent.schemas import Claim, Insight


def _item(title="Банк России сохранил ключевую ставку на уровне четырнадцати процентов годовых до конца года", actions=None):
    c = Claim(text="Кредиты останутся дорогими", origin="model_inference")
    return Insight(sources=["article:1"], title=title, what_happened=[c], consequences=[c], actions=actions or [],
                   why_it_matters=[c], basis=[], llm_relevance=0.5, llm_impact=0.5, llm_confidence=0.5)


def test_fallback_card_is_short_and_valid():
    card = fallback_card(_item(actions=["Проверить график платежей по кредитам и лизингу в ближайшие месяцы"]))
    assert card.icon in ICONS and card.icon == "bank"
    assert len(card.headline.rstrip("…").split()) <= MAX_WORDS and len(card.hint.rstrip("…").split()) <= MAX_WORDS


def test_make_cards_without_model_uses_fallback():
    cards, usage = make_cards([_item(), _item("Контейнерные перевозки из Китая подорожали")])
    assert usage is None and len(cards) == 2 and cards[1].icon in ("logistics", "world")


def test_pick_icon_default():
    assert pick_icon("что-то совсем другое") == "news"


def test_ensure_cards_tolerates_old_digest():
    from agent.cardmeta import ensure_cards
    raw = ensure_cards({"items": [{"title": "Курс юаня вырос до 12 рублей за единицу валюты сегодня утром"}]})
    assert raw["items"][0]["card"]["icon"] == "currency" and raw["items"][0]["card"]["hint"]


def test_roles_fixed_set_with_prompts():
    from agent.roles import ROLES, role_prompt
    assert list(ROLES) == ["owner", "ceo", "cfo", "accountant", "treasurer", "clevel", "other"]
    for rid in ROLES:
        assert len(role_prompt(rid)) > 400
    assert role_prompt("придумал_сам") == role_prompt("other") and "общими и применимыми ко всем" in role_prompt(None)


def test_emoji_stripped_from_card_text():
    from agent.cardmeta import ensure_cards
    raw = ensure_cards({"items": [{"card": {"icon": "chart", "headline": "📉 Рубль укрепился", "hint": "Проверить закупки 🛒"}}]})
    assert raw["items"][0]["card"] == {"icon": "chart", "headline": "Рубль укрепился", "hint": "Проверить закупки"}
