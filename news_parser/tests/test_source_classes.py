import pytest
import yaml

from news_parser.settings import ROOT, get_settings
from news_parser.source_classes import classes, facts_only, resolve

SETTINGS = get_settings()
SOURCES = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text("utf-8"))


def test_every_source_has_known_class():
    for src in SOURCES:
        assert str(src["class"]) in classes(SETTINGS), src["id"]
        assert "trust" not in src, f"{src['id']}: достоверность задаётся классом"


def test_threshold_takes_classes_1_to_7():
    taken = {k for k, v in classes(SETTINGS).items() if v["trust"] >= SETTINGS.cfg.sources.min_trust}
    assert taken == {"1", "2", "3", "4", "5", "6", "7", "alfa"}


def test_below_threshold_source_is_disabled():
    blog = resolve({"id": "tg", "class": 9, "enabled": True}, SETTINGS)
    assert blog["enabled"] is False and blog["credibility_class"] == "9"
    agency = resolve({"id": "interfax", "class": 2}, SETTINGS)
    assert agency["enabled"] is True and agency["trust"] == 0.9


def test_unknown_class_rejected():
    with pytest.raises(ValueError):
        resolve({"id": "x", "class": 42}, SETTINGS)


def test_only_facts_from_professional_analytics():
    assert facts_only("4", SETTINGS)
    assert not facts_only("2", SETTINGS) and not facts_only("alfa", SETTINGS)


def test_polled_sources_cover_every_taken_class():
    polled = {str(s["class"]) for s in SOURCES if s["type"] not in ("alfa_analytics", "external")}
    assert polled == {"1", "2", "3", "4", "5", "6", "7"}


class _Facts:
    def execute(self, sql, params):
        assert "FROM facts" in sql
        return [{"article_id": 1, "text": "a", "quote": "q", "kind": "fact", "confidence": 1, "chunk_idx": 0},
                {"article_id": 1, "text": "b", "quote": "q", "kind": "forecast", "confidence": 1, "chunk_idx": 0},
                {"article_id": 2, "text": "c", "quote": "q", "kind": "opinion", "confidence": 1, "chunk_idx": 0}]


def test_api_drops_forecasts_of_class_4_and_gives_class_not_weight():
    from news_parser.api.v1 import serialize

    row = dict(id=1, url="u", title="t", description=None, published_at=None, published_at_source=None,
               fetched_at=None, status="body_done", event_type=None, business_relevance=None, header_json={},
               event_id=None, source_id="nkr", source_name="НКР", source_type="media", source_class="4")
    rating, media = serialize(_Facts(), [row, row | {"id": 2, "source_id": "rbc", "source_class": "3"}], {"facts"})
    assert [f["kind"] for f in rating["facts"]] == ["fact"]
    assert [f["kind"] for f in media["facts"]] == ["opinion"]
    assert rating["source"] == {"id": "nkr", "name": "НКР", "type": "media", "class": "4",
                                "class_name": "Профессиональная аналитика"}
