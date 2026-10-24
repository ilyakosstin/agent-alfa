from datetime import timedelta

from tests.conftest import T0, make_article

CARD = {"title": "ЦБ сохранил ставку 14%", "lead": "ЦБ: ставка 14% сохранится до лета", "event_type": "monetary_policy", "categories": ["ECON"], "horizon": "tactical", "certainty_level": 4,
        "event_time": None, "entities": [{"name": "Банк России", "type": "regulator"}], "facts": []}


def handler_factory(level_for=None, calls=None):
    def h(role, system, user, tag):
        if calls is not None:
            calls.append(tag)
        if tag.startswith("story_match"):
            ids = [x for x in __import__("re").findall(r"\[(st_\d+)\]", user)]
            lv = (level_for or {}).get(tag.split(":")[1], 0)
            return {"matches": [{"story_id": i, "level": lv, "why": "тест"} for i in ids]}
        if tag.startswith("story_card"):
            return CARD
        raise AssertionError(tag)
    return h


def ents(*n):
    return list(n)


def test_repeat_joins_without_llm_and_update_rebuilds_card(mk_service):
    calls = []
    svc, _ = mk_service(handler_factory(level_for={"a3": 2, "a4": 2}, calls=calls))
    a1 = make_article("a1", "ЦБ сохранил ставку 14%", entities=["Банк России", "Совет директоров"], numbers=[("ключевая ставка", 14.0, "%")])
    a2 = make_article("a2", "ЦБ сохранил ставку 14%", dt=T0 + timedelta(hours=2), source="rbc", entities=["Банк России", "Совет директоров"],
                      numbers=[("ключевая ставка", 14.0, "%")])
    a3 = make_article("a3", "ЦБ: ставка 14% сохранится до лета", dt=T0 + timedelta(hours=20), source="vedomosti", entities=["Банк России", "Совет директоров", "Аналитики"])
    log = svc.ingest([a1, a2, a3])
    assert [x["decision"] for x in log] == ["new", "join", "join"]
    assert [c for c in calls if c.startswith("story_match")] == ["story_match:a3"]   # перепечатка — без судьи, продолжение — через судью
    s = svc.store.stories.list_stories()
    assert len(s) == 1 and s[0].n_outlets == 3 and s[0].status == "developing"
    roles = {a.article_id: a.role for a in s[0].articles}
    assert roles["a2"] == "repeat" and roles["a3"] == "update"
    assert s[0].card_version == 1                                          # карточка пересобрана один раз за пакет
    svc.ingest([make_article("a4", "ЦБ: ставка 14% сохранится до лета, добавил новость", dt=T0 + timedelta(hours=22), entities=["Банк России", "Совет директоров", "Минфин"])])
    assert svc.store.stories.list_stories()[0].card_version == 2         # новый факт → пересборка


def test_ingest_idempotent(mk_service):
    svc, _ = mk_service(handler_factory())
    a = make_article("a1", "ЦБ сохранил ставку", entities=["Банк России"])
    svc.ingest([a])
    log = svc.ingest([a])
    assert log[0]["decision"] == "already" and len(svc.store.stories.list_stories()) == 1


def test_same_topic_different_event_not_merged(mk_service):
    svc, _ = mk_service(handler_factory(level_for={"a2": 1}))
    a1 = make_article("a1", "ЦБ сохранил ключевую ставку", entities=["Банк России"], event_type="monetary_policy")
    a2 = make_article("a2", "ЦБ сохранил ключевую ставку на декабрьском заседании", dt=T0 + timedelta(hours=30), entities=["Банк России"], event_type="monetary_policy")
    svc.ingest([a1, a2])
    stories = svc.store.stories.list_stories()
    assert len(stories) == 2 and stories[1].previous_story_id == stories[0].story_id


def test_llm_judge_joins_at_level_two(mk_service):
    svc, _ = mk_service(handler_factory(level_for={"a2": 2}))
    a1 = make_article("a1", "Минфин рассматривает ужесточение ипотеки", entities=["Минфин"], event_type="real_estate_construction")
    a2 = make_article("a2", "Минфин уточнил параметры ужесточения ипотеки", dt=T0 + timedelta(hours=5), entities=["Минфин"], event_type="real_estate_construction")
    svc.ingest([a1, a2])
    stories = svc.store.stories.list_stories()
    assert len(stories) == 1 and stories[0].articles[1].same_event_level == 2


def test_closed_story_does_not_accept(mk_service):
    svc, _ = mk_service(handler_factory(level_for={"a2": 3}))
    a1 = make_article("a1", "ЦБ сохранил ставку", entities=["Банк России"])
    a2 = make_article("a2", "ЦБ сохранил ставку", dt=T0 + timedelta(days=10), entities=["Банк России"])
    svc.ingest([a1, a2])
    st = svc.store.stories.list_stories()
    assert len(st) == 2 and st[0].status == "closed"


def test_without_llm_uses_similarity_and_fallback_card(mk_service):
    svc, _ = mk_service(None)
    a1 = make_article("a1", "ЦБ сохранил ставку 14%", entities=["Банк России"])
    a2 = make_article("a2", "ЦБ сохранил ставку 14%", dt=T0 + timedelta(hours=1), source="rbc", entities=["Банк России"])
    a3 = make_article("a3", "Курс доллара вырос на 2,5%", dt=T0 + timedelta(hours=1), event_type="fx", entities=["Минфин"])
    svc.ingest([a1, a2, a3])
    st = svc.store.stories.list_stories()
    assert len(st) == 2 and "card_fallback" in st[0].flags and st[0].title


def test_card_drops_ungrounded_facts(mk_service):
    card = dict(CARD, facts=[{"text": "верно", "quote": "ЦБ сохранил ставку 14%", "article_id": "a1", "kind": "fact"},
                             {"text": "выдумка", "quote": "Совет директоров назначил нового председателя", "article_id": "a1", "kind": "fact"}])
    h = lambda role, system, user, tag: card if tag.startswith("story_card") else {"matches": []}  # noqa: E731
    svc, _ = mk_service(h)
    svc.ingest([make_article("a1", "ЦБ сохранил ставку 14%", entities=["Банк России"])])
    s = svc.store.stories.list_stories()[0]
    assert [f.text for f in s.facts] == ["верно"]
