import json
from datetime import timedelta

import httpx

from news_rating.models import Story
from news_rating.store_api import ApiStoryStore
from tests.conftest import T0, make_article
from tests.test_stories import CARD, handler_factory


def test_from_group_builds_story_from_external_event(mk_service):
    svc, _ = mk_service(handler_factory())
    arts = [make_article("a1", "ЦБ сохранил ставку 14%", entities=["Банк России"]),
            make_article("a2", "Ставка 14% сохранена", dt=T0 + timedelta(hours=3), source="rbc", trust=0.85, entities=["Банк России", "Совет директоров"])]
    sb = svc.stories
    s = sb.from_group("st_ev_1", arts)
    assert [a.article_id for a in s.articles] == ["a1", "a2"] and s.n_outlets == 2 and s.dirty and s.articles[0].role == "main"
    sb.build_card("st_ev_1")
    again = sb.from_group("st_ev_1", arts, previous=svc.store.stories.get_story("st_ev_1"))
    assert not again.dirty and again.card_version == 1                            # состав не изменился — карточка не пересобирается
    arts.append(make_article("a3", "ЦБ: ставка сохранится до лета", dt=T0 + timedelta(hours=9), source="vedomosti", entities=["Минфин"]))
    grown = sb.from_group("st_ev_1", arts, previous=again)
    assert grown.dirty and grown.articles[-1].role == "update" and len(grown.articles) == 3


def test_api_story_store_reads_parser(monkeypatch):
    now = T0.isoformat()
    story = Story(story_id="ev_5", first_seen=T0, last_updated=T0, title="Сюжет", card_version=1, analyzed_version=1).model_dump(mode="json")

    def fake_get(url, params=None, timeout=None):
        req = httpx.Request("GET", url)
        if url.endswith("/stories"):
            return httpx.Response(200, request=req, json={"total": 1, "items": [story]})
        if url.endswith("/stories/ev_5"):
            return httpx.Response(200, request=req, json={"story": story, "articles": []})
        if url.endswith("/health"):
            return httpx.Response(200, request=req, json={"ok": True})
        return httpx.Response(404, request=req)

    monkeypatch.setattr(httpx, "get", fake_get)
    st = ApiStoryStore("h", 1)
    assert st.up() and st.list_stories()[0].story_id == "ev_5" and st.get_story("ev_5").title == "Сюжет"
    assert st.get_story("ev_404") is None
    try:
        st.save_story(Story(story_id="x", first_seen=T0, last_updated=T0))
        raise AssertionError("запись должна быть запрещена")
    except PermissionError:
        pass
