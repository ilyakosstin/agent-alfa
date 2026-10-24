import json

import pytest

from news_rating.models import CompanyTag
from news_rating.onboard import build_profile
from news_rating.profile import apply_answers, completeness, validate_answers
from news_rating.sens import SensFactor, SensOut, industry_prior, merge_dependency
from tests.conftest import MOCK


def answers(cid):
    return json.loads((MOCK / "answers" / f"{cid}.json").read_text("utf-8"))["answers"]


def test_mock_answers_valid(res):
    for cid in ["B1", "B2", "B3", "B4", "B5", "B6"]:
        assert validate_answers(res, answers(cid)) == [], cid


def test_validation_errors(res):
    e = validate_answers(res, {"Q02": {"b2c_mass": 50}, "Q05": "many", "Q99": "x", "Q01": [{"tag": "PROPERTY.B2B"}]})
    assert any("сумма долей" in x for x in e) and any("Q05" in x for x in e) and any("Q99" in x for x in e) and any("Q01" in x for x in e)


def test_rules_for_baker(res):
    d = apply_answers(res, answers("B1"))
    tags = {(t.tag, t.role) for t in d.tags.values()}
    assert ("PROPERTY.FLOATING_RATE_DEBT", None) in tags and ("COMMODITY.GRAIN", "INPUT") in tags and ("PROPERTY.MIGRANT_LABOR", None) in tags
    assert d.rule_dep["ECON.KEY_RATE"]["level"] == 3                      # плавающий кредит
    assert d.rule_dep["ECON.AGRI_PRICES"]["level"] == 3                   # зерно как сырьё
    assert d.rule_dep["LEG.LABOR_MIGRATION"]["level"] == 3                # 25% мигрантов
    assert d.rule_dep["SOC.LABOR_MARKET"]["level"] == 3                   # ФОТ 28% (порог 25)
    ind = {t.tag: t.weight for t in d.tags.values() if t.tag.startswith("INDUSTRY")}
    assert ind["INDUSTRY.10.71"] == pytest.approx(0.7)


def test_role_matters_for_commodity(res):
    out = apply_answers(res, {"Q11": [{"tag": "COMMODITY.GRAIN", "role": "OUTPUT"}]})
    assert out.rule_dep["ECON.AGRI_PRICES"]["level"] == 4 and out.rule_dep["POL.TRADE_POLICY"]["level"] == 3
    inp = apply_answers(res, {"Q11": [{"tag": "COMMODITY.GRAIN", "role": "INPUT"}]})
    assert inp.rule_dep["ECON.AGRI_PRICES"]["level"] == 3 and "POL.TRADE_POLICY" not in inp.rule_dep


def test_completeness(res):
    d = apply_answers(res, answers("B1"))
    c, miss = completeness(res, d.answered)
    assert c == 1.0 and miss == []
    c2, miss2 = completeness(res, {"Q01"})
    assert c2 < 0.2 and "finance" in miss2


def test_industry_prior_inherits_and_weights(res):
    tags = [CompanyTag(tag="INDUSTRY.01.11", weight=1.0)]
    p = industry_prior(res, tags)
    assert p["ECON.AGRI_PRICES"] == 4 and p["ENV.WEATHER_CLIMATE"] == 4        # наследует раздел A
    mix = industry_prior(res, [CompanyTag(tag="INDUSTRY.K", weight=0.5), CompanyTag(tag="INDUSTRY.F", weight=0.5)])
    assert mix["ECON.KEY_RATE"] == 4 or mix["ECON.KEY_RATE"] == 3


def test_merge_rules_llm_limits(res):
    rule = {"ECON.KEY_RATE": {"level": 3, "why": ["Q12"]}, "ECON.LOGISTICS": {"level": 2, "why": ["Q10"]}}
    prior = {"ECON.GAS": 2}
    llm = SensOut(factors=[SensFactor(factor="ECON.KEY_RATE", level=1, why="x", basis=["Q12"]),         # занизить правило нельзя
                           SensFactor(factor="ECON.LOGISTICS", level=4, why="x", basis=["Q10"]),         # не больше шага вверх
                           SensFactor(factor="ECON.INFLATION", level=3, why="x", basis=[]),              # без правила и без основания: на шаг ниже
                           SensFactor(factor="ECON.OIL_FUEL", level=3, why="x", basis=["Q11"]),          # LLM единственный источник
                           SensFactor(factor="ECON", level=4, why="x", basis=["Q1"])])                   # остаток категории: потолок
    dep = merge_dependency(res, rule, prior, llm)
    assert dep["ECON.KEY_RATE"].level == 3 and dep["ECON.KEY_RATE"].confidence == "high"
    assert dep["ECON.LOGISTICS"].level == 3
    assert dep["ECON.INFLATION"].level == 2 and dep["ECON.INFLATION"].confidence == "low"
    assert dep["ECON.OIL_FUEL"].level == 3 and dep["ECON.OIL_FUEL"].confidence == "low"
    assert dep["ECON"].value <= res.scoring["factor_channel"]["category_sens_cap"]
    assert dep["ECON.GAS"].confidence == "medium"


def test_build_profile_without_llm(res):
    p = build_profile(res, "B1", answers("B1"), name="Хлебный дом")
    assert p.completeness == 1.0 and "special_skipped" in p.flags and "llm_skipped" in p.flags
    assert p.dependency["ECON.KEY_RATE"].level >= 3 and p.profile_version == 1
    p2 = build_profile(res, "B1", answers("B1"), prev=p)
    assert p2.profile_version == 2
