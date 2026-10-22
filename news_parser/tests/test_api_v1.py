import pytest

from news_parser.http import BlockedAddress, ensure_public
from news_parser.pipeline import filter_decision
from news_parser.relevance import Rubrics
from news_parser.settings import ROOT

RUBRICS = Rubrics.load(ROOT / "config" / "rubrics.yaml")


@pytest.mark.parametrize("url", ["http://127.0.0.1/", "http://10.0.0.5/x", "http://192.168.1.1/", "http://[::1]/",
                                 "http://169.254.169.254/latest/meta-data", "ftp://1.1.1.1/"])
def test_ensure_public_blocks_internal(url):
    with pytest.raises(BlockedAddress):
        ensure_public(url)


def test_ensure_public_allows_global_ip():
    ensure_public("https://1.1.1.1/")


def test_requested_article_bypasses_filter():
    art = {"source_type": "media", "rubric": "спорт", "url": "https://e.ru/sport/1", "title": "t", "text": "x",
           "meta_json": {}, "priority": 1}
    assert filter_decision(art, RUBRICS, None, None, 500)[0] == "pass"
    art["priority"] = 0
    assert filter_decision(art, RUBRICS, None, None, 500)[0] == "drop"
