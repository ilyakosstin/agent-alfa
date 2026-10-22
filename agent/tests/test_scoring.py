import copy
import statistics

import pytest

from agent import scoring
from agent.agent import make_deps
from agent.eval import load_eval
from agent.scoring import Scorer, component


def test_labels_must_include_outrank_must_not_include(cfg):
    """Без LLM: статьи из must_include в среднем важнее must_not_include (SPEC §7)."""
    scenarios, labels = load_eval(cfg)
    for sc in scenarios:
        d = make_deps(cfg, sc.company_id, sc.role)
        b = d.companies.get(sc.company_id)

        def imp(ref):
            kind, _, i = ref.partition(":")
            a = d.news.get(i) if kind == "article" else d.web.page(i)
            return d.scorer.score(b, a, sc.role).importance

        lb = labels[sc.id]
        good, bad = [imp(r) for r in lb.must_include], [imp(r) for r in lb.must_not_include]
        assert statistics.mean(good) > statistics.mean(bad), (sc.id, good, bad)


def test_breakdown_and_reasons_explain_score(cfg):
    d = make_deps(cfg, "U_1941", "cfo")
    r = d.scorer.score(d.companies.get("U_1941"), d.news.get("5"), "cfo")
    assert r.importance > 0.5
    assert set(r.breakdown) >= {"direct_match", "sensitivity", "freshness", "role_fit", "penalties"}
    assert any(x.startswith("country:КИТАЙ") for x in r.reasons)
    assert any(x.startswith("sensitivity:cny_rub") for x in r.reasons)


def test_gate_blocks_unrelated_news(cfg):
    d = make_deps(cfg, "U_44792", "ceo")
    r = d.scorer.score(d.companies.get("U_44792"), d.news.get("21"), "ceo")  # метро Москвы
    assert r.importance < cfg.digest.min_importance


def test_shown_history_penalizes(cfg):
    d = make_deps(cfg, "U_212593", "cfo")
    b = d.companies.get("U_212593")
    a = d.news.get("16")
    r = d.scorer.score(b, a, "cfo")
    assert "already_shown" in r.reasons and r.breakdown["penalties"] >= 0.5
    d2 = make_deps(cfg, "U_5658", "ceo")  # другой компании это событие не показывали
    assert "already_shown" not in d2.scorer.score(d2.companies.get("U_5658"), a, "ceo").reasons


def test_role_changes_score(cfg):
    d = make_deps(cfg, "U_5658")
    b, a = d.companies.get("U_5658"), d.news.get("1")
    assert d.scorer.score(b, a, "treasurer").importance > d.scorer.score(b, a, "accountant").importance


def test_new_component_is_function_plus_yaml_line(cfg):
    """Критерий готовности: новый компонент = функция + строка в scoring.yaml, ядро не меняется."""
    d = make_deps(cfg, "U_5658")

    @component("test_only_always_half")
    def _half(c, a, ctx):
        return 0.5, ["half"]

    try:
        sc = copy.deepcopy(d.scorer.cfg)
        sc["combine"]["weights"]["test_only_always_half"] = 0.5
        s = Scorer(sc, d.news, d.companies, d.macro, d.now, 7)
        r = s.score(d.companies.get("U_5658"), d.news.get("1"), "ceo")
        assert r.breakdown["test_only_always_half"] == 0.5 and "half" in r.reasons
    finally:
        scoring.COMPONENTS.pop("test_only_always_half")


def test_unknown_component_in_yaml_fails_fast(cfg):
    d = make_deps(cfg, "U_5658")
    sc = copy.deepcopy(d.scorer.cfg)
    sc["combine"]["weights"]["nope"] = 1
    with pytest.raises(ValueError):
        Scorer(sc, d.news, d.companies, d.macro, d.now, 7)


def test_final_importance_mixes_heuristic_and_llm(cfg):
    d = make_deps(cfg, "U_5658")
    assert d.scorer.final_importance(1, 1, 1, 1) == 1.0
    assert d.scorer.final_importance(0, 0, 0, 0) == 0.0
    assert d.scorer.final_importance(0.5, 0.5, 0.5, 0.5) == 0.5
