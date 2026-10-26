import tarfile

from agent import seed


def test_apply_unpacks_only_when_nothing_computed(cfg, tmp_path, monkeypatch):
    src = tmp_path / "src"
    (src / "pipeline").mkdir(parents=True)
    (src / "pipeline" / "pipeline.db").write_bytes(b"db")
    arc = tmp_path / "seed.tar.gz"
    with tarfile.open(arc, "w:gz") as t:
        t.add(src / "pipeline" / "pipeline.db", "pipeline/pipeline.db")
    monkeypatch.setattr(seed, "SEED", arc)
    c = cfg.model_copy(update={"trace": cfg.trace.model_copy(update={"dir": str(tmp_path / "runs")})})
    assert seed.apply(c) is True and (c.runs_dir / "pipeline" / "pipeline.db").read_bytes() == b"db"
    (c.runs_dir / "pipeline" / "pipeline.db").write_bytes(b"mine")
    assert seed.apply(c) is False and (c.runs_dir / "pipeline" / "pipeline.db").read_bytes() == b"mine"   # свои данные не затираем


def test_run_view_humanizes_actions_and_progress(monkeypatch):
    from types import SimpleNamespace

    from agent import server
    ev = lambda tool, **args: {"kind": "tool", "ts": "t", "data": {"tool": tool, "args": args}}  # noqa: E731
    events = [ev("get_company_profile"), ev("verify_quote"), ev("get_article"), ev("get_article"), ev("search_alfa_kb"),
              ev("report_progress", percent=40, stage="Читаю аналитику банка")]
    monkeypatch.setitem(server.STATES, "r1", SimpleNamespace(events=events))
    v = server._run_view("r1", "running")
    assert [a["text"] for a in v["actions"]] == ["Изучаю профиль вашей компании", "Читаю материалы новостей", "Ищу позицию Альфа-Банка", "Читаю аналитику банка"]
    assert v["actions"][1]["count"] == 2 and v["percent"] == 40          # verify_quote — мелкое, пропущено
    done = server._run_view("r1", "done")
    assert done["percent"] == 100 and done["actions"][-1]["text"] == "Анализ готов"
