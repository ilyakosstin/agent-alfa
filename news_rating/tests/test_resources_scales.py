import copy
import json

import pytest

from news_rating.resources import Resources
from news_rating.scales import ScaleError, Scales


def test_resources_valid_and_limits(res):
    assert res.validate() == []
    assert len(res.factors) <= 50 and len(res.tree.parent) <= 250
    # у каждой категории ровно один остаток, 7 категорий STEEPLE
    assert len(res.categories) == 7 and sum(res.is_category(f) for f in res.factors) == 7


def test_resources_validation_catches_errors(res):
    bad = copy.deepcopy(res)
    bad.tags_doc["tags"][0]["parent"] = "NOPE"
    bad.tree = type(res.tree)(bad.tags_doc["tags"])
    assert any("NOPE" in e for e in bad.validate())


def test_scale_render_and_values(res):
    s = res.scales
    t = s.render("impact_magnitude")
    assert "| 3 |" in t and "сильное" in t and "числа не придумывай" in t
    assert s.value_of("impact_magnitude", 3) == 0.75
    assert s.value_of("certainty", 1) == 0.5 and s.value_of("certainty", 4) == 1.0
    assert s.valid("direction", "threat") and not s.valid("direction", "bad")
    assert not s.valid("impact_magnitude", 0.7) and not s.valid("impact_magnitude", 9) and not s.valid("impact_magnitude", True)


def test_scale_coerce_and_step(res):
    s = res.scales
    assert s.coerce("impact_magnitude", 77) == (0, True)
    assert s.coerce("impact_magnitude", 2) == (2, False)
    assert s.step("dependency_level", 4, 1) == 4 and s.step("dependency_level", 0, -1) == 0 and s.step("dependency_level", 2, -1) == 1
    assert s.level_for_value("dependency_level", 0.65) == 3


def test_scale_values_come_from_file_not_code(res):
    """Изменение значения в scales.json меняет результат; новый уровень принимается без правок кода."""
    d = copy.deepcopy(res.scales.data)
    d["scales"]["impact_magnitude"]["levels"][3]["value"] = 0.6
    d["scales"]["impact_magnitude"]["levels"].append({"level": 5, "value": 1.0, "label": "новый", "criteria": "тест"})
    s2 = Scales(d)
    assert s2.value_of("impact_magnitude", 3) == 0.6 and s2.valid("impact_magnitude", 5)


def test_scale_validation_rejects_bad_files():
    with pytest.raises(ScaleError):
        Scales({"scales": {"x": {"type": "ordinal", "levels": [{"level": 1, "value": 0.5, "criteria": "a"}, {"level": 1, "value": 0.6, "criteria": "b"}]}}})
    with pytest.raises(ScaleError):
        Scales({"scales": {"x": {"type": "ordinal", "levels": [{"level": 1, "value": 0.9, "criteria": "a"}, {"level": 2, "value": 0.2, "criteria": "b"}]}}})
