"""Фоновый конвейер: цикл (sync → triage → notify → quick), настройки, быстрый анализ заглушкой, глубокий анализ, REST (без сети и LLM)."""
import json
import time

import pytest
from fastapi.testclient import TestClient

from agent import pipeline_api, server
from agent.pipeline import Pipeline
from agent.rating_hub import RatingHub


@pytest.fixture
def pcfg(cfg, tmp_path):
    return cfg.model_copy(update={
        "rating": cfg.rating.model_copy(update={"var": str(tmp_path / "rating"), "llm": "off", "tool_dataset": "agent"}),
        "trace": cfg.trace.model_copy(update={"dir": str(tmp_path / "runs")}),
        "pipeline": cfg.pipeline.model_copy(update={"dataset": "agent", "triage_llm": "off", "quick_agent": "stub", "keep_threshold": 0.0,
                                                    "analyze_threshold": 0.0, "notify_threshold": 0.0, "max_quick_per_company": 2,
                                                    "companies": ["U_5658", "U_212593"], "story_window_days": 3650})})


@pytest.fixture
def pl(pcfg):
    p = Pipeline(pcfg, RatingHub(pcfg), server.run_agent_sync, server.start_run_async)
    p.db_path = p.dir / "pipeline.db"
    yield p
    p.stop()


def wait_idle(p, timeout=180):
    t0 = time.time()
    while p.state == "running" and time.time() - t0 < timeout:
        time.sleep(0.1)
    assert p.state == "idle"


def test_settings_roundtrip_and_validation(pl):
    assert pl.settings().enabled is False
    s = pl.update_settings({"enabled": True, "interval_sec": 60, "notify_threshold": 0.9})
    assert s.enabled and pl.settings().notify_threshold == 0.9
    with pytest.raises(ValueError):
        pl.update_settings({"nope": 1})
    with pytest.raises(Exception):
        pl.update_settings({"quick_agent": "gpt"})
    assert pl.reset_settings().notify_threshold == pl.cfg.pipeline.notify_threshold


def test_cycle_end_to_end_with_stub_agent(pl):
    pl.launch("manual")
    wait_idle(pl)
    cyc = pl.cycles()[0]
    assert cyc["status"] == "done", cyc
    st = cyc["summary"]["stages"]
    assert st["sync"]["onboarded"] and st["triage"]["new"] > 0 and st["quick"]["analyzed"] > 0
    stages = {e["stage"] for e in pl.events(limit=2000)}
    assert {"cycle", "sync", "triage", "quick", "notify"} <= stages                      # ход обработки записан в журнал
    items = pl.items("U_5658")
    assert items and items[0]["S"] >= items[-1]["S"]
    done = [i for i in items if i["status"] == "quick"]
    assert done and len(done) <= 2
    full = pl.item(done[0]["id"])
    assert full["quick"]["what_happened"] and full["quick"]["actions"] == []              # возможности быстрый анализ не выясняет
    assert "opportunities" in full["missing"] and full["quick_run_id"]
    assert (pl.cfg.runs_dir / full["quick_run_id"] / "digest.json").exists()               # прогон виден в «Прогонах»
    meta = json.loads((pl.cfg.runs_dir / full["quick_run_id"] / "run.json").read_text(encoding="utf-8"))
    assert meta["pipeline"] == "quick" and meta["mode"] == "quick"
    assert pl.notifications() and pl.status()["unread_notifications"] > 0
    assert pl.mark_read(None, "U_5658") > 0


def test_cycles_stop_working_when_nothing_changed(pl):
    """Сюжеты без результата (ошибка) повторяются не больше двух раз, отклонённые агентом — не повторяются; затем цикл пропускается: «ничего нового»."""
    pl.update_settings({"max_quick_per_company": 30, "quick_tool_calls_per_story": 12})
    for _ in range(4):
        pl.launch("manual")
        wait_idle(pl)
        last = pl.cycles()[0]
        if last["summary"]["stages"].get("skipped"):
            break
    assert last["summary"]["stages"]["skipped"] == "nothing_new" and last["status"] == "done"
    pl.launch("manual", force=True)                     # force обходит пропуск
    wait_idle(pl)
    assert "skipped" not in pl.cycles()[0]["summary"]["stages"]


def test_stage_switches_and_disabled_quick(pl):
    pl.update_settings({"stage_quick": False, "stage_notify": False})
    pl.launch("manual")
    wait_idle(pl)
    st = pl.cycles()[0]["summary"]["stages"]
    assert "quick" not in st and st["triage"]["notified"] == 0
    assert not [i for i in pl.items() if i["status"] == "quick"]
    assert pl.events(level="important")[-1]["stage"] == "cycle"


def test_cancel_between_stages(pl):
    pl.launch("manual")
    pl.cancel()
    wait_idle(pl)
    assert pl.cycles()[0]["status"] in ("cancelled", "done")


def test_deep_analysis_uses_quick_result(pl):
    pl.launch("manual")
    wait_idle(pl)
    it = next(i for i in pl.items("U_5658") if i["status"] == "quick")
    out = pl.deep("U_5658", [it["id"]], stub=True)
    t0 = time.time()
    while time.time() - t0 < 120 and pl.item(it["id"])["status"] == "deep_running":
        time.sleep(0.2)
    d = pl.item(it["id"])
    assert d["status"] == "deep" and d["deep_run_id"] == out["run_id"], d
    q = (pl.cfg.runs_dir / out["run_id"] / "run.json").read_text(encoding="utf-8")
    assert "быстрого анализа" in q and '"pipeline": "deep"' in q
    with pytest.raises(ValueError):
        pl.deep("U_5658", [999999])


def test_rest_api(pcfg, pl):
    pipeline_api._pl = pl
    cl = TestClient(server.app)
    assert cl.get("/api/pipeline/status").json()["state"] == "disabled"
    r = cl.put("/api/pipeline/settings", json={"interval_sec": 120}).json()
    assert r["settings"]["interval_sec"] == 120
    assert cl.put("/api/pipeline/settings", json={"bogus": 1}).status_code == 422
    assert cl.put("/api/pipeline/settings", json={"quick_agent": "x"}).status_code == 422
    assert cl.post("/api/pipeline/run", json={"stages": ["nope"]}).status_code == 422
    assert cl.post("/api/pipeline/run", json={"stages": ["sync", "triage"]}).status_code == 202
    wait_idle(pl)
    assert cl.post("/api/pipeline/run", json={"stages": ["triage"]}).status_code == 202
    wait_idle(pl)
    assert cl.get("/api/pipeline/cycles").json()[0]["status"] == "done"
    items = cl.get("/api/pipeline/items", params={"company": "U_5658"}).json()
    assert items and cl.get(f"/api/pipeline/items/{items[0]['id']}").json()["view"]["article_refs"]
    assert cl.get("/api/pipeline/items/99999").status_code == 404
    assert cl.get("/api/pipeline/events", params={"tail": True, "limit": 5}).json()
    assert {c["id"] for c in cl.get("/api/pipeline/companies").json()} >= {"U_5658"}
    assert cl.post("/api/pipeline/notifications/read", json={}).json()["marked"] >= 0
    assert cl.post("/api/pipeline/deep", json={"company_id": "U_5658", "item_ids": [99999], "stub": True}).status_code == 422
    assert cl.post("/api/pipeline/reset").json()["ok"] and not cl.get("/api/pipeline/items").json()


def test_interrupted_cycle_is_marked_after_restart(pcfg, pl):
    pl.db.x("INSERT INTO cycles(started,trigger,status,summary) VALUES(?,?,?,?)", ("2026-10-25T10:00:00", "schedule", "running", "{}"))
    p2 = Pipeline(pcfg, RatingHub(pcfg), server.run_agent_sync, server.start_run_async, db_path=pl.db_path)
    assert p2.cycles()[0]["status"] == "interrupted"


def test_story_is_not_processed_twice_for_company(pl):
    """Повторный цикл (даже принудительный) не анализирует и не уведомляет о том же сюжете для той же компании второй раз."""
    pl.launch("manual")
    wait_idle(pl)
    first = {(i["company_id"], i["story_id"]): i for c in ("U_5658", "U_212593") for i in pl.items(c)}
    runs = {k: pl.item(v["id"])["quick_run_id"] for k, v in first.items() if v["status"] == "quick"}
    notes = len(pl.notifications(limit=1000))
    assert runs and notes
    pl.launch("manual", force=True)
    wait_idle(pl)
    second = {(i["company_id"], i["story_id"]): i for c in ("U_5658", "U_212593") for i in pl.items(c)}
    assert len(second) == len(first)                                                      # строка на пару (компания, сюжет), не на проход
    assert {k: pl.item(second[k]["id"])["quick_run_id"] for k in runs} == runs            # быстрый анализ того же сюжета не повторялся
    assert len(pl.notifications(limit=1000)) == notes                                      # и уведомления не дублируются
    assert pl.db.q("SELECT COUNT(*) n FROM (SELECT 1 FROM items GROUP BY company_id, story_id HAVING COUNT(*) > 1)")[0]["n"] == 0


def test_agents_limit_and_activity_priority(pl):
    assert pl.settings().max_agents == 1                         # по умолчанию один фоновый агент (1–3, config.yaml → pipeline.max_agents)
    assert pl.settings().max_total_agents == 5                   # всего агентов, включая agent run пользователей, не больше пяти
    assert pl.by_activity(["A", "B", "C"]) == ["A", "B", "C"]    # без заходов порядок исходный
    pl.visit("C"); pl.visit("C"); pl.visit("B")
    assert pl.by_activity(["A", "B", "C"]) == ["C", "B", "A"]    # активнее — раньше
    assert pl.status()["visits"] == {"C": 2, "B": 1}


def test_quick_runs_at_most_max_agents_at_once(pl, monkeypatch):
    import threading
    active, peak, lock = [0], [0], threading.Lock()
    real = pl.run_agent

    def slow(*a, **k):
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        time.sleep(0.4)
        try:
            return real(*a, **k)
        finally:
            with lock:
                active[0] -= 1
    pl.run_agent = slow
    pl.update_settings({"max_agents": 1})
    pl.launch("manual")
    wait_idle(pl)
    assert peak[0] <= 1
    server.PIPELINE = pl                                         # пользователь видит только уже разобранные сюжеты: с карточкой, ссылкой на прогон и id сюжета
    got = server.client_latest("U_5658")
    assert got["digest"]["items"] and all(i["card"]["headline"] and i["run_id"] and i["story_id"] for i in got["digest"]["items"])


def test_client_latest_waits_until_ready(pl):
    from fastapi import HTTPException
    server.PIPELINE = pl
    with pytest.raises(HTTPException) as e:
        server.client_latest("U_5658")
    assert e.value.status_code == 404


def test_deep_run_rules_and_result(pl, monkeypatch):
    """Agent run по кнопке: один на пользователя, потолок агентов, результат с совокупным анализом по постоянной ссылке (run_id)."""
    from fastapi import HTTPException
    server.PIPELINE = pl
    monkeypatch.setattr(server, "cfg", pl.cfg)
    monkeypatch.setattr(server, "_llm_configured", lambda: False)   # заглушка вместо настоящей модели: быстро и без токенов
    body = server.DeepDigestIn(user_id="user-aaaa-1", role="cfo")
    with pytest.raises(HTTPException) as e:                              # подборка ещё не готова
        server.client_deep_start("U_5658", body)
    assert e.value.status_code == 422 and server.client_user_run("user-aaaa-1") == {"state": "none"}
    pl.launch("manual")
    wait_idle(pl)
    run_id = server.client_deep_start("U_5658", body)["run_id"]
    assert server.client_user_run("user-aaaa-1")["run_id"] == run_id
    with pytest.raises(HTTPException) as e:                              # второй agent run того же пользователя
        server.client_deep_start("U_5658", body)
    assert e.value.status_code == 409
    pl.update_settings({"max_total_agents": 1})                          # потолок исчерпан фоновыми агентами
    with pytest.raises(HTTPException) as e:
        server.client_deep_start("U_5658", server.DeepDigestIn(user_id="user-bbbb-2"))
    assert e.value.status_code == 429
    for _ in range(1200):
        got = server.client_run(run_id)
        if got["state"] != "running":
            break
        time.sleep(0.5)
    assert got["state"] == "done", [x["msg"] for x in server.STATES[run_id].events if x.get("level") == "error"]
    assert got["overall"] and got["user_id"] == "user-aaaa-1" and got["story_ids"]


def test_client_feed_shows_background_analysis(pl):
    """Экран клиента: лента из фоновой обработки (без ожидания агента), глубокий анализ по кнопке — с ролью пользователя."""
    pipeline_api._pl = pl
    cl = TestClient(server.app)
    pl.launch("manual")
    wait_idle(pl)
    feed = cl.get("/api/client/U_5658/feed", params={"role": "cfo"}).json()
    assert feed["source"] == "pipeline" and feed["items"] and feed["notifications"]
    it = feed["items"][0]
    assert it["insight"]["what_happened"] and not it["deep"] and it["missing"] and it["level"] in ("high", "mid", "low")
    r = cl.post("/api/pipeline/deep", json={"company_id": "U_5658", "item_ids": [it["item_id"]], "stub": True, "role": "cfo"})
    assert r.status_code == 202
    t0 = time.time()
    while time.time() - t0 < 120 and pl.item(it["item_id"])["status"] == "deep_running":
        time.sleep(0.2)
    run = json.loads((pl.cfg.runs_dir / r.json()["run_id"] / "run.json").read_text(encoding="utf-8"))
    assert run["role"] == "cfo"
    again = next(x for x in cl.get("/api/client/U_5658/feed").json()["items"] if x["item_id"] == it["item_id"])
    assert again["status"] == "deep"
    if again["deep"]:                     # заглушка агента может не включить этот сюжет в глубокий разбор — тогда остаётся быстрый
        assert not again["missing"] and again["run_id"] == r.json()["run_id"]
