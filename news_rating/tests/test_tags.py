import pytest

from news_rating.tags import Idf, clause_score, match_item


def test_sim_cases(res):
    t = res.tree
    assert t.sim("INDUSTRY.56", "INDUSTRY.56") == 1.0
    assert t.sim("INDUSTRY.56", "INDUSTRY.56.10") == 1.0                         # компания внутри адресата
    assert t.sim("INDUSTRY.56.10", "INDUSTRY.56") == pytest.approx(2 / 3)       # адресат уже, чем тег компании
    assert t.sim("INDUSTRY.10.71", "INDUSTRY.10.51") == pytest.approx(2 / 3)    # братья
    assert t.sim("INDUSTRY.A", "INDUSTRY.B") == 0.0                             # разные разделы
    assert t.sim("INDUSTRY.56", "PROPERTY.B2B") == 0.0                          # разные фасеты
    assert t.sim("INDUSTRY.56.10", "INDUSTRY.55") == pytest.approx(1 / 3)


def test_depth_and_ancestors(res):
    t = res.tree
    assert t.depth("INDUSTRY.I") == 1 and t.depth("INDUSTRY.56") == 2 and t.depth("INDUSTRY.56.10") == 3
    assert t.ancestors("INDUSTRY.56.10") == ["INDUSTRY.56", "INDUSTRY.I"]
    assert "INDUSTRY.56.10" in t.descendants("INDUSTRY.I")


def test_match_item_and_role(res):
    ct = [{"tag": "COMMODITY.GRAIN", "role": "INPUT", "weight": 1.0, "confidence": 1.0}]
    m, _ = match_item(res.tree, {"tag": "COMMODITY.GRAIN", "role": "INPUT"}, ct)
    assert m == 1.0
    m2, _ = match_item(res.tree, {"tag": "COMMODITY.GRAIN", "role": "OUTPUT"}, ct, role_mismatch=0.5)
    assert m2 == 0.5
    m3, _ = match_item(res.tree, {"tag": "COMMODITY.AGRI"}, ct)       # адресат шире тега компании
    assert m3 == 1.0


def test_clause_and_or(res):
    ct = [{"tag": "INDUSTRY.56.10", "weight": 1.0, "confidence": 1.0}, {"tag": "PROPERTY.HAS_DEBT", "weight": 1.0, "confidence": 1.0}]
    idf = Idf()      # N<10 → idf = 1
    both = [{"tag": "INDUSTRY.56"}, {"tag": "PROPERTY.HAS_DEBT"}]
    assert clause_score(res.tree, both, ct, idf)[0] == 1.0
    half = [{"tag": "INDUSTRY.56"}, {"tag": "PROPERTY.EXPORTER"}]       # «И»: среднее — одно совпало, другое нет
    assert clause_score(res.tree, half, ct, idf)[0] == pytest.approx(0.5)


def test_idf_rare_tag_weighs_more(res):
    sets = [{"PROPERTY.HAS_DEBT"}] * 11 + [{"PROPERTY.HAS_DEBT", "PROPERTY.SANCTIONS_EXPOSED"}]
    idf = Idf.build(res.tree, sets, min_companies=10)
    assert idf("PROPERTY.SANCTIONS_EXPOSED") > idf("PROPERTY.HAS_DEBT")
    assert Idf.build(res.tree, sets[:3])("PROPERTY.HAS_DEBT") == 1.0       # мало компаний → единица
