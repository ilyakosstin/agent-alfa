"""Рейтинг сюжетов в агенте: хаб наборов данных, REST для дашборда, инструмент rated_stories (без сети и без LLM)."""
import time

import pytest
from fastapi.testclient import TestClient

from agent import tools as T
from agent.agent import make_deps
from agent.config import load_config
from agent.rating_hub import RatingHub, to_rating_article
from agent.repos.mock import MockNewsRepo


@pytest.fixture
def rcfg(cfg, tmp_path):
    return cfg.model_copy(update={"rating": cfg.rating.model_copy(update={"var": str(tmp_path / "rating"), "llm": "off"}),
                                  "trace": cfg.trace.model_copy(update={"dir": str(tmp_path / "runs")})})


def wait(job, timeout=120):
    t0 = time.time()
    while job.status == "running" and time.time() - t0 < timeout:
        time.sleep(0.05)
    assert job.status == "done", job.summary
    return job


def test_agent_articles_become_rating_articles(cfg):
    news = MockNewsRepo(cfg.data_dir)
    arts = [to_rating_article(a) for a in news.all() if a.header]
    assert len(arts) > 10
    with_event = [a for a in arts if any(e.type == "event" for e in a.entities)]
    assert with_event and all(a.source.trust > 0 for a in arts) and all(a.title for a in arts)


def test_hub_sources_and_answers(rcfg):
    h = RatingHub(rcfg)
    assert {"B1", "B6"} <= set(h.answers("rating_mock")) and {"U_5658", "U_212593"} <= set(h.answers("agent"))
    assert len(h.articles("rating_mock")) == 84 and len(h.articles("agent")) >= 10
    assert h.llm_mode("auto") in ("live", "replay") and h.llm_mode("off") == "off"
    with pytest.raises(ValueError):
        h.start("parser", "ingest")           # сюжеты parser строит news_parser


def test_pipeline_without_llm_end_to_end_and_tool(rcfg, tmp_path):
    """Весь конвейер без LLM (запасные карточки и анализ по подсказкам) + инструмент агента + итоговая важность."""
    c = rcfg.model_copy(update={"rating": rcfg.rating.model_copy(update={"tool_dataset": "agent"})})
    h = RatingHub(c)
    job = wait(h.start("agent", "pipeline", {"llm": "off", "company_ids": ["U_5658", "U_212593"]}))
    assert job.summary["ingest"]["stories"] >= 5 and set(job.summary["rated"]) >= {"U_5658"}
    kinds = {e["kind"] for e in job.events}
    assert {"onboard", "story", "impact", "rate", "stage", "status"} <= kinds           # ход работы виден в ленте
    deps = make_deps(c, "U_5658", "cfo", run_dir=tmp_path / "run")
    ctx = type("C", (), {"deps": deps})()
    r = T.rated_stories(ctx, "U_5658", limit=5, tiers=["critical", "shown", "below_floor"])
    assert r["items"] and r["dataset"] == "agent" and r["items"][0]["rank"] >= r["items"][-1]["rank"]
    it = r["items"][0]
    assert it["article_refs"][0].startswith("article:") and it["S"] >= 0 and "drivers" in it
    assert deps.trace.seen_base(it["article_refs"][0])                                   # ссылки из инструмента проходят проверку агента
    assert T.rated_stories(ctx, "U_1941")["error"] == "forbidden"


def test_tool_reports_missing_data(rcfg, tmp_path):
    c = rcfg.model_copy(update={"rating": rcfg.rating.model_copy(update={"var": str(tmp_path / "empty")})})
    deps = make_deps(c, "U_5658", "cfo", run_dir=tmp_path / "run")
    ctx = type("C", (), {"deps": deps})()
    assert T.rated_stories(ctx, "U_5658")["error"] == "no_rating_data"


def test_rating_api(rcfg, tmp_path, monkeypatch):
    from agent import rating_api, server
    monkeypatch.setattr(server, "cfg", rcfg)
    rating_api.init(rcfg)
    from agent import rating_hub
    rating_hub._hub = None
    cl = TestClient(server.app)
    res = cl.get("/api/rating/resources").json()
    assert res["validation"] == [] and len(res["factors"]["factors"]) <= 50 and len(res["tags"]["tags"]) <= 250
    ds = cl.get("/api/rating/datasets").json()
    assert {d["id"] for d in ds["datasets"]} == {"rating_mock", "agent", "parser"}
    assert cl.post("/api/rating/agent/jobs", json={"kind": "onboard", "company": {"company_id": "X1", "answers": {"Q05": "bogus"}}}).status_code == 422
    r = cl.post("/api/rating/agent/jobs", json={"kind": "onboard", "company_ids": ["U_5658"], "llm": "off"})
    assert r.status_code == 202
    jid = r.json()["job_id"]
    j = rating_hub._hub.jobs[jid]
    wait(j)
    prof = cl.get("/api/rating/agent/profiles/U_5658").json()
    assert prof["dependency_view"] and prof["tags_view"] and prof["completeness"] > 0.9
    assert all(v >= 0 for v in (d["value"] for d in prof["dependency_view"]))            # знака нет: значения только неотрицательные
    assert cl.get(f"/api/rating/jobs/{jid}").json()["status"] == "done"
    assert any(x["job_id"] == jid for x in cl.get("/api/rating/jobs").json())
    with cl.stream("GET", f"/api/rating/jobs/{jid}/events") as ev:                       # SSE отдаёт накопленные события и закрывается
        body = "".join(ev.iter_text())
    assert "onboard" in body and '"status": "done"' in body
