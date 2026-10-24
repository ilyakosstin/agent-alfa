import math

import pytest

from news_rating.relevance import Rater, aggregate, combine, decay_nor
from news_rating.tags import Idf
from tests.conftest import T0, make_profile, make_story


def test_decay_nor_numbers():
    assert decay_nor([0.65], 0.5) == pytest.approx(0.65)
    assert decay_nor([0.6, 0.6, 0.6], 0.5) == pytest.approx(0.76, abs=0.005)
    assert decay_nor([0.5] * 5, 0.5) == pytest.approx(0.70, abs=0.01)
    assert aggregate([0.2, 0.7], "max", 0.5) == 0.7 and aggregate([], "decay_nor", 0.5) == 0.0


def rater(res, store, llm=None, emb=None, now=T0):
    return Rater(res, store, llm, emb, now=now)


def test_spec_example_factor_channel(res, store):
    """SPEC §12.6: 0.794 до LLM."""
    story = make_story(res, impact={"ECON.KEY_RATE": 3, "ECON.INFLATION": 1})
    prof = make_profile(res, dep={"ECON.KEY_RATE": 3, "ECON.INFLATION": 2})
    r = rater(res, store).rate(story, prof, Idf())
    assert r.channels["R_factor"] == pytest.approx(0.794, abs=0.001)
    assert r.S_pre == pytest.approx(0.794, abs=0.001) and r.tier == "shown"          # 0.65 ≤ S < 0.85


def test_unsigned_same_dependency_same_score(res, store):
    story = make_story(res, impact={"ECON.FX_USD_EUR": 3})
    exporter = make_profile(res, "EXP", dep={"ECON.FX_USD_EUR": 3})
    importer = make_profile(res, "IMP", dep={"ECON.FX_USD_EUR": 3})
    r = rater(res, store)
    assert r.rate(story, exporter, Idf()).S == r.rate(story, importer, Idf()).S


def test_pair_and_aggregation_ablations(res, store):
    import copy
    story = make_story(res, impact={"ECON.KEY_RATE": 2, "ECON.INFLATION": 2})
    prof = make_profile(res, dep={"ECON.KEY_RATE": 2, "ECON.INFLATION": 2})
    base = rater(res, store).rate(story, prof, Idf(), force=True).channels["R_factor"]
    r2 = copy.copy(res)
    r2.scoring = copy.deepcopy(res.scoring)
    r2.scoring["factor_channel"].update(pair="product", aggregation="max")
    ab = Rater(r2, store, None, None, now=T0).rate(story, prof, Idf(), force=True).channels["R_factor"]
    assert ab == pytest.approx(0.25) and base > 0.5            # произведение 0.5·0.5, а геометрическое среднее сохраняет шкалу


def test_zero_when_no_dependency(res, store):
    story = make_story(res, impact={"ECON.GAS": 4})
    r = rater(res, store).rate(story, make_profile(res, dep={"ECON.KEY_RATE": 3}), Idf())
    assert r.S == 0 and r.tier == "below_pre"


def test_tag_channel_audience_clauses(res, store):
    story = make_story(res, audience=[[{"tag": "INDUSTRY.56"}, {"tag": "PROPERTY.MIGRANT_LABOR"}], [{"tag": "INDUSTRY.A"}]])
    inside = make_profile(res, "A", tags=[("INDUSTRY.56.10",), ("PROPERTY.MIGRANT_LABOR",)])
    other = make_profile(res, "B", tags=[("INDUSTRY.62",)])
    r = rater(res, store)
    assert r.tag_channel(story, inside, Idf())[0] == 1.0
    assert r.tag_channel(story, other, Idf())[0] == 0.0
    assert r.tag_channel(make_story(res), inside, Idf())[0] == 0.0           # универсальный сюжет: R_tag = 0 (канал, не фильтр)
    only_tags = combine({"w_factor": 1.0, "w_insight": 0.7, "w_tag": 0.4}, 0, 0, 1.0)
    assert only_tags == pytest.approx(0.4) and only_tags < res.scoring["thresholds"]["t_floor"]       # одной тематики для показа мало


def test_special_channel_with_hash_embedder(res, store):
    from news_rating.embeddings import HashEmbedder
    emb = HashEmbedder(384)
    story = make_story(res, special_audience=["компании, планирующие открытие точек в торговых центрах Казани в 2027 году"])
    story.special_embeddings = [list(map(float, emb.embed([story.special_audience[0]])[0]))]
    story.embedder = "hash"
    near = make_profile(res, "N")
    near.special = [type("S", (), {})()] if False else near.special
    from news_rating.models import SpecialItem
    near.special = [SpecialItem(text="Планируем открыть 20 новых точек в Казани в 2027 году, в первую очередь в торговых центрах",
                                embedding=list(map(float, emb.embed(["Планируем открыть 20 новых точек в Казани в 2027 году, в первую очередь в торговых центрах"])[0])))]
    near.embedder = "hash"
    far = make_profile(res, "F")
    far.special = [SpecialItem(text="Обжиг кирпича даёт выбросы фтора", embedding=list(map(float, emb.embed(["Обжиг кирпича даёт выбросы фтора"])[0])))]
    far.embedder = "hash"
    rt = rater(res, store, emb=emb)
    assert rt.tag_channel(story, near, Idf())[0] > 0
    assert rt.tag_channel(story, far, Idf())[0] == 0
    rt0 = rater(res, store, emb=None)                                          # без эмбеддингов SPECIAL не участвует
    assert rt0.tag_channel(story, near, Idf())[0] == 0


def pair_handler(app=None, grade=None, direction="threat", counter=None, bad_first=False):
    state = {"n": 0}

    def h(role, system, user, tag):
        if counter is not None:
            counter.append(tag)
        state["n"] += 1
        if bad_first and state["n"] == 1:
            return {"factors": [{"factor": "ECON.KEY_RATE", "applicability": 9, "direction": "threat", "why": "x", "basis": ["Q12"]}], "insights": [], "overall": {"direction": "threat"}}
        return {"factors": [{"factor": f, "applicability": a, "direction": direction, "why": "x", "basis": ["Q12"]} for f, a in (app or {}).items()],
                "insights": [{"id": i, "grade": g, "conditions": "c", "action": "a", "basis": ["Q15"]} for i, g in (grade or {}).items()],
                "overall": {"direction": direction, "note": "n"}}
    return h


def test_llm_pair_analysis_applies_multiplier_and_direction(mk_service, res):
    svc, be = mk_service(pair_handler({"ECON.KEY_RATE": 3, "ECON.INFLATION": 1}))
    story = make_story(res, impact={"ECON.KEY_RATE": 3, "ECON.INFLATION": 1})
    prof = make_profile(res, dep={"ECON.KEY_RATE": 3, "ECON.INFLATION": 2})
    svc.store.stories.save_story(story)
    svc.store.save_profile(prof)
    r = svc.score_story("st_0001", "C1")
    assert r.llm["called"] and r.direction == "threat"
    assert r.S == pytest.approx(0.763, abs=0.002) and r.S_pre == pytest.approx(0.794, abs=0.002) and r.tier == "shown"
    assert any(d["factor"] == "ECON.INFLATION" and d["applicability"] == 1 for d in r.drivers)


def test_gate_skips_llm_below_pre(mk_service, res):
    calls = []
    svc, be = mk_service(pair_handler({}, counter=calls))
    story = make_story(res, impact={"ECON.GAS": 1})
    svc.store.stories.save_story(story)
    svc.store.save_profile(make_profile(res, dep={"ECON.GAS": 1}))
    r = svc.score_story("st_0001", "C1")
    assert not r.llm["called"] and calls == [] and r.tier == "below_pre"


def test_invalid_level_retries_then_ok(mk_service, res):
    calls = []
    svc, _ = mk_service(pair_handler({"ECON.KEY_RATE": 3}, counter=calls, bad_first=True))
    svc.store.stories.save_story(make_story(res, impact={"ECON.KEY_RATE": 3}))
    svc.store.save_profile(make_profile(res, dep={"ECON.KEY_RATE": 3}))
    r = svc.score_story("st_0001", "C1")
    assert len(calls) == 2 and r.llm["called"] and r.S > 0.7


def test_applicability_zero_removes_factor(mk_service, res):
    svc, _ = mk_service(pair_handler({"ECON.KEY_RATE": 0}, direction="neutral"))
    svc.store.stories.save_story(make_story(res, impact={"ECON.KEY_RATE": 3}))
    svc.store.save_profile(make_profile(res, dep={"ECON.KEY_RATE": 3}))
    r = svc.score_story("st_0001", "C1")
    assert r.S == 0 and r.needs_review and r.direction == "neutral"


def test_insights_decaying_grades(mk_service, res):
    from news_rating.models import StoryInsight
    ins = [StoryInsight(id=f"i{k}", content=f"возможность {k}", audience=[]) for k in (1, 2, 3)]
    svc, _ = mk_service(pair_handler({}, grade={"i1": 1, "i2": 1, "i3": 1}))
    story = make_story(res, impact={"ECON.GAS": 1}, insights=ins, audience=[[{"tag": "INDUSTRY.A"}]])
    svc.store.stories.save_story(story)
    prof = make_profile(res, dep={"ECON.GAS": 4}, tags=[("INDUSTRY.01.11",)])
    svc.store.save_profile(prof)
    r = svc.score_story("st_0001", "C1")
    weak = r.channels["R_ins"]
    svc2, _ = mk_service(pair_handler({}, grade={"i1": 3, "i2": 0, "i3": 0}), sub="second")
    svc2.store.stories.save_story(story)
    svc2.store.save_profile(prof)
    strong = svc2.score_story("st_0001", "C1").channels["R_ins"]
    assert strong > weak and strong == pytest.approx(1.0)                      # один сильный важнее трёх слабых
    assert weak == pytest.approx(1 - (1 - 0.33) * (1 - 0.5 * 0.33) * (1 - 0.25 * 0.33), abs=0.01)


def test_budget_exhaustion_marks_llm_skipped(mk_service, res):
    from news_rating.llm import Budget
    svc, _ = mk_service(pair_handler({"ECON.KEY_RATE": 3}))
    svc.llm.budget = Budget(0.0001, svc.store.root / "b.json")
    svc.llm.budget.add(1.0)
    svc.store.stories.save_story(make_story(res, impact={"ECON.KEY_RATE": 3}))
    svc.store.save_profile(make_profile(res, dep={"ECON.KEY_RATE": 3}))
    r = svc.score_story("st_0001", "C1")
    assert not r.llm["called"] and "llm_skipped" in r.trace["flags"] and r.S == r.S_pre


def test_certainty_multiplier(res, store):
    rumor = make_story(res, impact={"ECON.KEY_RATE": 3}, certainty_level=1)
    fact = make_story(res, "st_0002", impact={"ECON.KEY_RATE": 3}, certainty_level=4)
    prof = make_profile(res, dep={"ECON.KEY_RATE": 3})
    r = rater(res, store)
    assert r.rate(rumor, prof, Idf()).channels["R_factor"] == pytest.approx(0.75 * 0.5)
    assert r.rate(fact, prof, Idf()).channels["R_factor"] == pytest.approx(0.75)


def test_freshness_and_rank(res, store):
    from datetime import timedelta
    old = make_story(res, impact={"ECON.KEY_RATE": 3}, dt=T0 - timedelta(days=7), horizon="tactical")
    r = rater(res, store).rate(old, make_profile(res, dep={"ECON.KEY_RATE": 3}), Idf())
    assert r.freshness == pytest.approx(0.5, abs=0.01) and r.rank == pytest.approx(r.S * 0.5, abs=0.01)


def test_select_keeps_critical_and_top_k(mk_service, res):
    svc, _ = mk_service(None)
    from news_rating.models import RelevanceResult
    mk = lambda sid, tier, rank: RelevanceResult(story_id=sid, company_id="C", card_version=1, profile_version=1, S_pre=rank, S=rank, tier=tier, rank=rank)  # noqa: E731
    rs = [mk("a", "critical", 0.9), mk("b", "shown", 0.6), mk("c", "shown", 0.5), mk("d", "shown", 0.4), mk("e", "below_floor", 0.3)]
    assert [r.story_id for r in svc.select(rs, 2)] == ["a", "b"]
    assert [r.story_id for r in svc.select(rs, 10)] == ["a", "b", "c", "d"]
