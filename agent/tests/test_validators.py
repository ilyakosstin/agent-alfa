"""output_validator на испорченных Digest (SPEC §8)."""
import copy

import pytest
from pydantic_ai import ModelRetry

from agent import tools as T
from agent.schemas import BankFact, ChatAnswer, Claim, Digest, Insight, Step
from agent.validators import check_chat, check_digest


@pytest.fixture
def ready(make):
    """Агент «уже сходил» за статьёй, абзацем Альфы и профилем компании."""
    deps, ctx = make("U_5658", "ceo")
    T.get_company_profile(ctx, "U_5658")
    T.get_article(ctx, "article:8", part="chunks")
    T.get_article(ctx, "article:9", part="chunks")
    T.search_alfa_kb(ctx, "ключевая ставка пауза")
    T.get_macro_snapshot(ctx)
    return deps


def good_insight(**kw) -> Insight:
    base = dict(
        sources=["article:8"], title="Ипотека",
        what_happened=[Claim(text="Взнос растёт", origin="news_fact", refs=["article:8#chunk:0"],
                             quote="первоначальный взнос по льготной ипотеке повышается с 20% до 30%")],
        why_it_matters=[Claim(text="Компания строит жильё", origin="company_data", refs=["company:U_5658:f01"])],
        consequences=[Claim(text="Спрос может упасть", origin="model_inference", refs=["article:8#chunk:1"], applies="Компания строит жильё с ипотечными продажами", details=[
            Step(text="Взнос растёт", origin="news_fact", refs=["article:8#chunk:0"], quote="первоначальный взнос по льготной ипотеке повышается с 20% до 30%"),
            Step(text="Компания строит жильё", origin="company_data", refs=["company:U_5658:f01"])])],
        actions=["Пересмотреть график продаж"],
        bank_view=[Claim(text="Банк ждёт паузы", origin="alfa_view", refs=["alfa:alfa_rate_2026q4#p01"],
                         quote="Мы ожидаем, что Банк России сохранит ключевую ставку на уровне 14,0% до конца 2026 года")],
        basis=["article:8#chunk:0"], llm_relevance=0.8, llm_impact=0.7, llm_confidence=0.7)
    return Insight(**(base | kw))


def digest(*items) -> Digest:
    return Digest(company_id="U_5658", items=list(items))


def test_good_digest_passes(ready):
    assert check_digest(ready, digest(good_insight())) == []


def errs(deps, **kw):
    return "\n".join(check_digest(deps, digest(good_insight(**kw))))


def test_unknown_or_unseen_refs(ready):
    bad = Claim(text="x", origin="news_fact", refs=["article:11#chunk:0"], quote="Цены на новую строительную")
    assert "не был получен" in errs(ready, what_happened=[bad])
    assert "не существует" in errs(ready, what_happened=[Claim(text="x", origin="model_inference", refs=["article:8#chunk:9"])])
    assert "неверный формат" in errs(ready, basis=["что-то"])
    assert "чужая компания" in errs(ready, why_it_matters=[Claim(text="x", origin="company_data", refs=["company:U_1941:f01"])]) \
        or "не был получен" in errs(ready, why_it_matters=[Claim(text="x", origin="company_data", refs=["company:U_1941:f01"])])


def test_fabricated_quote_rejected(ready):
    c = Claim(text="x", origin="news_fact", refs=["article:8#chunk:0"], quote="взнос повышается до 50%")
    assert "цитата не найдена" in errs(ready, what_happened=[c])


def test_quote_normalization_accepted(ready):
    c = Claim(text="x", origin="news_fact", refs=["article:8#chunk:0"],
              quote="Минимальный  ПЕРВОНАЧАЛЬНЫЙ взнос по льготной ипотеке повышается с 20% до 30%")
    assert errs(ready, what_happened=[c]) == ""


def test_quote_required_for_news_and_alfa(ready):
    c = Claim(text="x", origin="news_fact", refs=["article:8#chunk:0"])
    assert "обязательна дословная quote" in errs(ready, what_happened=[c])


def test_origin_must_match_ref_kind(ready):
    c = Claim(text="x", origin="alfa_view", refs=["article:8#chunk:0"], quote="первоначальный взнос")
    assert "допускает только ссылки alfa:" in errs(ready, bank_view=[c])
    c2 = Claim(text="x", origin="company_data", refs=["article:8"])
    assert "допускает только ссылки company:" in errs(ready, why_it_matters=[c2])


def test_six_questions_required(ready):
    assert "why_it_matters" in errs(ready, why_it_matters=[])
    assert "company_data" in errs(ready, why_it_matters=[Claim(text="x", origin="model_inference", refs=["article:8#chunk:0"])])
    assert "consequences" in errs(ready, consequences=[])
    assert "basis" in errs(ready, basis=[])


QUOTE = "Мы ожидаем, что Банк России сохранит ключевую ставку на уровне 14,0% до конца 2026 года"


def with_bank_fact(**kw):
    fact = BankFact(text="Банк ждёт паузы по ставке", ref="alfa:alfa_rate_2026q4#p01", quote=QUOTE) if not kw else BankFact(**kw)
    return [Claim(text="Спрос может упасть", origin="model_inference", refs=["article:8#chunk:1"], reasoning="Ставка не снизится", bank_facts=[fact], applies="Компания зависит от кредитных ставок", details=[
        Step(text="Взнос растёт", origin="news_fact", refs=["article:8#chunk:0"], quote="первоначальный взнос по льготной ипотеке повышается с 20% до 30%"),
        Step(text="Компания строит жильё", origin="company_data", refs=["company:U_5658:f01"])])]


def test_bank_facts_in_consequences(ready):
    assert errs(ready, bank_view=[], consequences=with_bank_fact()) == ""
    bad_quote = with_bank_fact(text="x", ref="alfa:alfa_rate_2026q4#p01", quote="Банк ждёт снижения ставки до 5%")
    assert "цитата не найдена" in errs(ready, consequences=bad_quote)
    bad_ref = with_bank_fact(text="x", ref="article:8#chunk:0", quote="первоначальный взнос")
    assert "ref должен быть alfa:" in errs(ready, consequences=bad_ref)


def test_bank_facts_only_for_inference(ready):
    c = Claim(text="x", origin="news_fact", refs=["article:8#chunk:0"], quote="первоначальный взнос по льготной ипотеке",
              bank_facts=[BankFact(text="x", ref="alfa:alfa_rate_2026q4#p01", quote=QUOTE)])
    assert "только у model_inference" in errs(ready, what_happened=[c])


def test_bank_view_not_required(ready):
    assert errs(ready, bank_view=[]) == ""


def test_limits_and_duplicate_events(ready, make):
    dup = good_insight(sources=["article:9"],
                       what_happened=[Claim(text="x", origin="news_fact", refs=["article:9#chunk:0"],
                                            quote="первоначальный взнос по льготной ипотеке вырастет до 30%")])
    e = "\n".join(check_digest(ready, digest(good_insight(), dup)))
    assert "дублирует событие" in e
    ready.cfg = ready.cfg.model_copy(update={"digest": ready.cfg.digest.model_copy(update={"max_items": 1})})
    assert "максимум 1" in "\n".join(check_digest(ready, digest(good_insight(), good_insight())))


def test_macro_ref_needs_tool_call(make):
    deps, _ = make()
    assert deps.ref_error("macro:snapshot")
    deps.trace.seen.add("macro:snapshot")
    assert deps.ref_error("macro:snapshot") is None


def test_chat_claims_validated(ready):
    ok = ChatAnswer(text="a", claims=[Claim(text="x", origin="company_data", refs=["company:U_5658:f01"])])
    assert check_chat(ready, ok) == []
    bad = ChatAnswer(text="a", claims=[Claim(text="x", origin="news_fact", refs=["article:8#chunk:0"], quote="выдумка")])
    assert check_chat(ready, bad)


def test_finalize_derives_bank_view_from_facts():
    from agent.finalize import derive_bank
    it = good_insight(bank_view=[], consequences=with_bank_fact())
    derive_bank(it)
    assert not it.no_bank_view and it.bank_view[0].origin == "alfa_view" and it.bank_view[0].quote == QUOTE
    assert "alfa:alfa_rate_2026q4#p01" in it.consequences[0].refs
    it2 = good_insight(bank_view=[])
    derive_bank(it2)
    assert it2.no_bank_view


def test_consequence_needs_two_to_five_steps(ready):
    c = Claim(text="Спрос может упасть", origin="model_inference", refs=["article:8#chunk:1"])
    assert "от 2 до 5 шагов" in errs(ready, consequences=[c])


def test_consequence_needs_applicability_to_company(ready):
    c = good_insight().consequences[0].model_copy(update={"applies": ""})
    assert "applies" in errs(ready, consequences=[c])
    no_company = good_insight().consequences[0].model_copy(update={"details": good_insight().consequences[0].details[:1] * 2})
    assert "company_data" in errs(ready, consequences=[no_company])


def test_empty_actions_allowed(ready):
    assert errs(ready, actions=[]) == ""


def test_at_most_six_consequences(ready):
    c = good_insight().consequences[0]
    assert "не больше 6" in errs(ready, consequences=[c] * 7)
    assert "не больше 6" not in errs(ready, consequences=[c] * 6)
