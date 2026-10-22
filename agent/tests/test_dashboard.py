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
                                       trade_countries=["китай"], users=[{"name": "CEO", "role": "ceo"}]))
    assert cid == "U_M1"
    b = MockCompanyRepo(d).get(cid)
    assert b.tags.okved_sections == ["C"] and b.tags.size == "large" and b.tags.trade_countries == ["КИТАЙ"]
    assert "FOREIGN_TRADE" in b.tags.products and len(b.facts) >= 6
    assert yaml.safe_load((d / "companies/users.yaml").read_text())[cid][0]["role"] == "ceo"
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
