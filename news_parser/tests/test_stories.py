"""Сюжеты (stories.py): адаптер статей, бэкенд LLM поверх LlmClient; интеграция с PostgreSQL — при TEST_DATABASE_URL."""
import json
import os
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

pytest.importorskip("news_rating")
from news_parser import stories  # noqa: E402


class FakeLlm:
    def __init__(self):
        self.calls = []

    def chat_usage(self, stage, role, prompt_name, messages, article_id=None):
        self.calls.append((stage, role, prompt_name, messages))
        return json.dumps({"ok": True}), 11, 7, 0.02

    class budget:
        @staticmethod
        def exhausted():
            return False


def row(**kw):
    base = {"id": 7, "url": "https://x.test/7", "title": "ЦБ сохранил ставку", "feed_title": None, "description": "d",
            "published_at": datetime(2026, 10, 23, 12, tzinfo=timezone.utc), "fetched_at": None, "created_at": None, "event_type": "monetary_policy",
            "text": "Текст.", "source_id": "ria", "source_name": "РИА", "source_type": "news_agency", "source_trust": 0.85,
            "header_json": {"summary": "Кратко", "horizon": "months", "entities": [{"name": "Банк России", "type": "regulator"}]}}
    return base | kw


def test_to_rating_article_maps_header_and_facts():
    a = stories.to_rating_article(row(), [{"text": "t", "quote": "q", "kind": "fact", "confidence": 0.9}],
                                  [{"metric": "ставка", "value": 14.0, "unit": "%", "date": None, "quote": "q"}])
    from news_rating.models import Article

    art = Article.model_validate(a)
    assert art.id == "7" and art.horizon == "tactical" and art.source.trust == 0.85 and art.entities[0].name == "Банк России"
    assert art.facts[0].quote == "q" and art.numbers[0].value == 14.0 and art.summary == "Кратко"


def test_parser_backend_goes_through_llm_client_and_reports_usage():
    llm = FakeLlm()
    st = SimpleNamespace(model_id=lambda role: f"m-{role}")
    be = stories.ParserLlmBackend(llm, st)
    rep = be.complete("fast", "system", "user", "story_card:ev_1")
    assert rep.tokens_in == 11 and rep.tokens_out == 7 and rep.cost_rub == 0.02 and rep.model == "m-fast"
    assert llm.calls[0][0] == "stories" and llm.calls[0][2] == "story_card" and llm.calls[0][3][1]["content"] == "user"


def test_migration_adds_story_columns():
    sql = (stories.__file__.rsplit("/src/", 1)[0] + "/db/migrations/003_stories.sql")
    text = open(sql, encoding="utf-8").read()
    for col in ("story_id", "story_json", "card_version", "analyzed_version", "story_status", "story_updated_at"):
        assert col in text


def test_settings_have_stories_cfg(settings):
    c = settings.cfg.stories
    assert c.enabled and c.clustering in ("llm", "events") and c.resources.endswith("news_rating/resources")


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="нужен PostgreSQL с pgvector (TEST_DATABASE_URL)")
def test_pg_story_store_roundtrip(settings):
    from news_rating.models import Story
    from news_parser import db

    settings.env.database_url = os.environ["TEST_DATABASE_URL"]
    conn = db.connect(settings)
    db.migrate(conn, settings)
    store = stories.PgStoryStore(settings)
    sid = store.next_story_id()
    now = datetime(2026, 10, 24, tzinfo=timezone.utc)
    s = Story(story_id=sid, first_seen=now, last_updated=now, title="T", card_version=1, analyzed_version=1)
    store.save_story(s)
    got = store.get_story(sid)
    assert got and got.title == "T" and got.analyzed_version == 1
    s.flags = ["card_fallback"]
    store.save_story(s)
    row_ = conn.execute("SELECT analyzed_version FROM events WHERE story_id = %s", (sid,)).fetchone()
    assert row_["analyzed_version"] is None          # временная карточка не считается готовой
    conn.execute("DELETE FROM events WHERE story_id = %s", (sid,))
