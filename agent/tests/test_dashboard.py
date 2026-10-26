import shutil

import yaml

from agent.agent import run_digest
from agent.company_builder import NewCompany, create_company
from agent.repos.mock import MockCompanyRepo
from agent.stub import stub_model


def _data(cfg, tmp_path):
    dst = tmp_path / "mock_data"
    shutil.copytree(cfg.data_dir, dst)
    return dst


def test_create_company_roundtrip(cfg, tmp_path):
    d = _data(cfg, tmp_path)
    cid = create_company(d, NewCompany(name="ТехноМаш Урал", okved_code="25.62", okved_name="Металлообработка",
                                       revenue_mln_rub=3200, products=["LOA", "LEA"], drivers=["metals"],
                                       trade_countries=["китай"]))
    assert cid == "U_M1"
    b = MockCompanyRepo(d).get(cid)
    assert b.tags.okved_sections == ["C"] and b.tags.size == "large" and b.tags.trade_countries == ["КИТАЙ"]
    assert "FOREIGN_TRADE" in b.tags.products and len(b.facts) >= 6
    assert create_company(d, NewCompany(name="Вторая", okved_code="62.01", okved_name="ПО", revenue_mln_rub=100)) == "U_M2"


def test_agent_runs_on_created_company(cfg, tmp_path):
    d = _data(cfg, tmp_path)
    cid = create_company(d, NewCompany(name="ТехноМаш Урал", okved_code="25.62", okved_name="Металлообработка",
                                       revenue_mln_rub=3200, products=["LOA"], drivers=["metals", "key_rate"]))
    c = cfg.model_copy(update={"mock": cfg.mock.model_copy(update={"data_dir": str(d)}),
                               "trace": cfg.trace.model_copy(update={"dir": str(tmp_path / "runs")})})
    res = run_digest(c, cid, "ceo", model=stub_model(cid))
    assert res.digest.company_id == cid
    run = tmp_path / "runs" / res.run_id
    for f in ("digest.json", "digest.md", "agent.log", "trace.jsonl", "messages.json", "run.json"):
        assert (run / f).exists(), f


def test_partial_result_saved_on_limit(cfg, tmp_path):
    import json

    import pytest
    from pydantic_ai.exceptions import UsageLimitExceeded

    c = cfg.model_copy(update={"limits": cfg.limits.model_copy(update={"max_tool_calls": 3}),
                               "trace": cfg.trace.model_copy(update={"dir": str(tmp_path)})})
    with pytest.raises(UsageLimitExceeded):
        run_digest(c, "U_5658", "cfo", model=stub_model("U_5658"), run_id="r1")
    part = json.loads((tmp_path / "r1" / "partial.json").read_text(encoding="utf-8"))
    assert "UsageLimitExceeded" in part["error"] and part["sources"] and part["usage"]["tool_calls"] == 3


def test_news_from_api_service(cfg, tmp_path):
    """Режим news.source: api — ApiNewsRepo против заглушки сервиса news_parser (без сети)."""
    import sys
    from datetime import datetime, timedelta

    from fastapi.testclient import TestClient

    from agent.repos.api import ApiNewsRepo

    sys.path.insert(0, str(cfg.data_dir.parent / "scripts"))
    from fake_news_api import make_app

    client = TestClient(make_app(), base_url="http://news.test")
    repo = ApiNewsRepo(now=datetime.now().astimezone(), window_days=60, client=client, cache_sec=0)
    arts = repo.all()
    assert len(arts) >= 20 and all(a.header and a.chunks for a in arts)
    a = repo.get(next(x for x in arts if x.facts).id)
    assert a.paragraphs and a.facts[0].quote
    assert repo.search("ключевая ставка", 5)

    news_cfg = cfg.news.model_copy(update={"source": "api"})
    c = cfg.model_copy(update={"news": news_cfg, "trace": cfg.trace.model_copy(update={"dir": str(tmp_path)})})
    import agent.agent as A
    A.ApiNewsRepo = lambda *a_, **k: ApiNewsRepo(*a_, **{**k, "client": client, "window_days": 60})
    try:
        res = run_digest(c, "U_5658", "cfo", model=stub_model("U_5658"), run_id="api1")
    finally:
        A.ApiNewsRepo = ApiNewsRepo
    assert res.digest.items


def test_api_event_id_is_string():
    """news_parser отдаёт event_id числом (таблица events) — в модели агента это строка."""
    import sys

    from agent.repos.api import to_article
    from agent.config import load_config

    sys.path.insert(0, str(load_config().data_dir.parent / "scripts"))
    from fake_news_api import make_app
    from fastapi.testclient import TestClient

    it = TestClient(make_app(), base_url="http://news.test").get("/api/v1/news",
                                                                params={"include": "header,chunks,facts"}).json()["items"][0]
    assert to_article(it | {"event_id": 42}).event_id == "42"
    assert to_article(it | {"event_id": None}).event_id is None


def test_client_endpoints(cfg, tmp_path, monkeypatch):
    """Клиентский экран: последний дайджест, первоисточники, обратная связь."""
    from fastapi.testclient import TestClient

    import agent.server as S

    c = cfg.model_copy(update={"trace": cfg.trace.model_copy(update={"dir": str(tmp_path / "runs")})})
    res = run_digest(c, "U_5658", "cfo", model=stub_model("U_5658"), run_id="20990101_000000_U_5658")
    monkeypatch.setattr(S, "cfg", c)
    cl = TestClient(S.app)

    class Ready:                                   # подборку берём из фоновой обработки: готовые сюжеты с быстрым анализом
        def ready_items(self, cid):
            return [{"insight": it.model_dump(mode="json"), "story_id": f"ev_{i}", "S": 0.8, "updated": "2026-10-20T10:00:00", "run_id": res.run_id}
                    for i, it in enumerate(res.digest.items)] if cid == "U_5658" else []
    monkeypatch.setattr(S, "PIPELINE", Ready())
    r = cl.get("/api/client/U_5658/latest").json()
    assert r["run_id"] == res.run_id and r["digest"]["items"] and r["digest"]["items"][0]["story_id"] == "ev_0" and r["digest"]["items"][0]["card"]
    assert cl.get("/api/client/U_1941/latest").status_code == 404
    refs = r["digest"]["items"][0]["sources"]
    src = cl.get("/api/client/sources", params={"refs": ",".join(refs)}).json()
    assert src[0]["url"].startswith("http") and src[0]["title"]
    assert cl.post("/api/feedback", json={"company_id": "U_5658", "kind": "hide", "item_title": "x"}).status_code == 201
    assert cl.post("/api/feedback", json={"company_id": "U_5658", "kind": "bad", "item_title": "x"}).status_code == 422
    fb = cl.get("/api/feedback", params={"company_id": "U_5658"}).json()
    assert fb["summary"] == {"hide": 1} and fb["items"][0]["item_title"] == "x"


def test_client_notifications_need_ready_analysis(monkeypatch):
    from fastapi.testclient import TestClient

    import agent.server as S

    class P:
        def ready_items(self, cid):
            return []

        class db:
            @staticmethod
            def q(sql, args=()):
                return [{"id": 1, "story_id": "ev_1", "ts": "t", "reason": "x", "item_id": 1, "company_id": "U_5658"}]
    monkeypatch.setattr(S, "PIPELINE", P())
    assert TestClient(S.app).get("/api/client/U_5658/notifications").json() == []
