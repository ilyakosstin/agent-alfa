from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from news_rating import PACKAGE_ROOT
from news_rating.llm import FnBackend, Llm
from news_rating.models import Article, BusinessProfile, DependencyEntry, ImpactEntry, Story, StoryArticle
from news_rating.resources import Resources
from news_rating.service import RatingService
from news_rating.store import Store

MOCK = PACKAGE_ROOT / "mock"
T0 = datetime(2026, 10, 24, 9, 0, tzinfo=timezone.utc)


@pytest.fixture(scope="session")
def res() -> Resources:
    return Resources.load()


@pytest.fixture
def store(tmp_path) -> Store:
    return Store(tmp_path)


def make_article(aid: str, title: str, *, dt: datetime = T0, source: str = "interfax", trust: float = 0.9, summary: str | None = None,
                 event_type: str = "monetary_policy", entities: list[str] | None = None, numbers: list[tuple] | None = None, text: str | None = None) -> Article:
    return Article.model_validate({
        "id": aid, "title": title, "published_at": dt.isoformat(), "summary": summary or title, "event_type": event_type,
        "source": {"id": source, "name": source, "type": "news_agency", "trust": trust},
        "entities": [{"name": e, "type": "other"} for e in (entities or [])],
        "numbers": [{"metric": m, "value": v, "unit": u} for m, v, u in (numbers or [])],
        "facts": [{"text": title, "quote": title, "kind": "fact"}], "text": text or title})


def make_story(res, sid="st_0001", impact: dict[str, int] | None = None, *, audience=None, certainty_level=4, insights=None,
               dt: datetime = T0, horizon="tactical", **kw) -> Story:
    sc = res.scales
    s = Story(story_id=sid, card_version=1, first_seen=dt, last_updated=dt, title="Тест", lead="Лид", horizon=horizon, event_type="monetary_policy",
              certainty={"level": certainty_level}, analyzed_version=1, dirty=False, audience=audience or [],
              audience_scope="targeted" if audience else "universal", insights=insights or [],
              articles=[StoryArticle(article_id="a1", source="x", trust=0.9, published_at=dt, role="main")], **kw)
    s.impact = {f: ImpactEntry(level=l, value=sc.value_of("impact_magnitude", l), quote="цитата ставка сохранена") for f, l in (impact or {}).items()}
    return s


def make_profile(res, cid="C1", dep: dict[str, int] | None = None, tags: list[tuple] | None = None, **kw) -> BusinessProfile:
    sc = res.scales
    from news_rating.models import CompanyTag
    return BusinessProfile(company_id=cid, name=cid, profile_version=1,
                           tags=[CompanyTag(tag=t[0], role=t[1] if len(t) > 1 else None, weight=t[2] if len(t) > 2 else 1.0) for t in (tags or [])],
                           dependency={f: DependencyEntry(level=l, value=sc.value_of("dependency_level", l), confidence="high", source=["rule"], why=["тест"])
                                       for f, l in (dep or {}).items()}, **kw)


@pytest.fixture
def mk_service(tmp_path, res):
    """RatingService на подменённом LLM: handler(role, system, user, tag) -> dict."""
    def _make(handler=None, *, llm_mode="live", sub=""):
        be = FnBackend(handler) if handler else None
        svc = RatingService.create(var=tmp_path / sub if sub else tmp_path, llm_mode="off" if be is None else llm_mode, backend=be, embedder="hash")
        return svc, be
    return _make
