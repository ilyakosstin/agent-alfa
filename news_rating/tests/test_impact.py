from tests.conftest import make_article

CARD = {"title": "Минтруд предложил запрет", "lead": "Лид", "event_type": "labor_market", "categories": ["SOC"], "horizon": "tactical",
        "certainty_level": 2, "event_time": None, "entities": [{"name": "Минтруд", "type": "government"}], "facts": []}


def make_handler(impact_resp, calls=None):
    def h(role, system, user, tag):
        if calls is not None:
            calls.append(tag)
        if tag.startswith("story_card"):
            return CARD
        if tag.startswith("story_match"):
            return {"matches": []}
        if tag.startswith("story_impact"):
            return impact_resp(len([c for c in (calls or []) if c.startswith("story_impact")]))
        raise AssertionError(tag)
    return h


ART = make_article("a1", "Минтруд предложил закрыть для мигрантов работу в общепите", event_type="labor_market", entities=["Минтруд"],
                   text="Минтруд подготовил поправки: с 1 июля 2027 года мигранты по патенту лишатся права работать в общепите. Ведомство объясняет меру приоритетом для россиян.")
GOOD = {"factors": [{"factor": "LEG.LABOR_MIGRATION", "level": 3, "quote": "с 1 июля 2027 года мигранты по патенту лишатся права работать в общепите", "why": "запрет"},
                    {"factor": "SOC.LABOR_MARKET", "level": 2, "quote": "Этой цитаты нет в тексте нигде", "why": "рост зарплат"}],
        "residual_categories": [{"factor": "SOC", "level": 2, "quote": "приоритетом для россиян"}],
        "audience_scope": "targeted", "audience": [[{"tag": "INDUSTRY.56"}, {"tag": "PROPERTY.MIGRANT_LABOR", "role": "INPUT"}], [{"tag": "НЕТ.ТАКОГО"}]],
        "special_audience": ["компании с мигрантами в штате"], "insights": [{"id": "i1", "content": "автоматизировать", "audience": [[{"tag": "INDUSTRY.10"}]]}], "noise": False}


def test_impact_grounding_audience_cleaning_and_residual(mk_service, res):
    calls = []
    svc, _ = mk_service(make_handler(lambda n: GOOD, calls))
    svc.ingest([ART])
    svc.analyze()
    s = svc.store.stories.list_stories()[0]
    assert s.impact["LEG.LABOR_MIGRATION"].level == 3 and s.impact["LEG.LABOR_MIGRATION"].value == 0.75
    assert s.impact["SOC.LABOR_MARKET"].level == 1 and "quote_ungrounded" in s.impact["SOC.LABOR_MARKET"].flags      # цитаты нет → понижено до 1
    assert "SOC" not in s.impact                                          # остаток категории подавлен: модель уже назвала узкий SOC.LABOR_MARKET (уровень 2)
    assert "impact_coerced" in s.flags                                    # неизвестный тег в audience: повтор не помог, ответ приведён к допустимому
    assert s.audience == [[{"tag": "INDUSTRY.56"}, {"tag": "PROPERTY.MIGRANT_LABOR"}]]    # неизвестный тег убран, роль у PROPERTY отброшена
    assert s.audience_scope == "targeted" and s.special_audience == ["компании с мигрантами в штате"] and len(s.special_embeddings) == 1
    assert s.insights[0].id == "i1" and s.analyzed_version == s.card_version


def test_impact_retry_on_bad_ids_then_ok(mk_service):
    calls = []
    bad = {"factors": [{"factor": "ECON.NOPE", "level": 9, "quote": "x"}], "audience": [], "insights": []}
    svc, _ = mk_service(make_handler(lambda n: bad if n == 1 else GOOD, calls))
    svc.ingest([ART])
    svc.analyze()
    assert sum(c.startswith("story_impact") for c in calls) == 2
    assert "LEG.LABOR_MIGRATION" in svc.store.stories.list_stories()[0].impact


def test_impact_noise_and_universal(mk_service):
    noise = {"factors": [], "residual_categories": [], "audience_scope": "universal", "audience": [], "special_audience": [], "insights": [], "noise": True}
    svc, _ = mk_service(make_handler(lambda n: noise))
    svc.ingest([ART])
    svc.analyze()
    s = svc.store.stories.list_stories()[0]
    assert s.impact == {} and "noise" in s.flags and s.audience_scope == "universal"


def test_impact_not_recomputed_without_change(mk_service):
    calls = []
    clean = dict(GOOD, audience=[[{"tag": "INDUSTRY.56"}]])
    svc, _ = mk_service(make_handler(lambda n: clean, calls))
    svc.ingest([ART])
    svc.analyze()
    svc.analyze()
    assert sum(c.startswith("story_impact") for c in calls) == 1


def test_impact_fallback_without_llm(mk_service):
    svc, _ = mk_service(None)
    svc.ingest([ART])
    svc.analyze()
    s = svc.store.stories.list_stories()[0]
    assert "impact_fallback" in s.flags and set(s.impact) <= {"SOC.LABOR_MARKET", "LEG.LABOR_MIGRATION"} and all(e.level == 1 for e in s.impact.values())
