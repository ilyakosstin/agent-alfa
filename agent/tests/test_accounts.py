"""База компаний, регистрация по Synthetic ID, вход по логину и роли, правка компании и ролей (/api/...)."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from agent import accounts_api
from agent.company_import import _companies
from agent.store import CompanyStore, normalize_roles, slug

from test_company_import import HEAD, ROWS


@pytest.fixture
def client(cfg, tmp_path, monkeypatch):
    d = tmp_path / "data"
    d.mkdir()
    (d / "df_Uid_data_hack.csv").write_text("\n".join([HEAD, *ROWS]) + "\n", encoding="utf-8")
    (d / "df_Uid_payment_hack.csv").write_text("BENEFICIARY;PAYER;PAY_AMT;PAY_CNT\nU_3;U_1;300.0;3\n", encoding="utf-8")
    monkeypatch.setenv("AGENT_DATASET_DIR", str(d))
    _companies.cache_clear()
    c = cfg.model_copy(update={"trace": cfg.trace.model_copy(update={"dir": str(tmp_path / "runs")})})
    accounts_api.init(c)
    app = FastAPI()
    app.include_router(accounts_api.router)
    return TestClient(app)


def test_seed_moves_mocks_into_db(cfg, tmp_path):
    st = CompanyStore(sqlite_path=tmp_path / "a.db", seed_dir=cfg.data_dir)
    assert set(st.ids()) >= {"U_5658", "U_1941"}
    rec = st.get("U_5658")
    assert rec["login"] == "stroyalyans-grupp" and rec["answers"]["Q19"] == "gt15" and rec["origin"] == "seed"
    assert [r["key"] for r in st.roles("U_5658")] == ["owner", "ceo", "cfo", "accountant", "treasurer", "clevel", "other"]   # набор ролей фиксирован
    assert st.roles("U_5658")[0]["description"]                      # описание роли из пресета
    assert set(st.answers()) >= {"U_5658"}


def test_roles_are_fixed_and_custom_ones_ignored():
    r = normalize_roles([{"title": "Юрист", "description": "Санкции и суды"}])
    assert [x["key"] for x in r] == ["owner", "ceo", "cfo", "accountant", "treasurer", "clevel", "other"] and r[-1]["title"] == "Другая роль"
    assert normalize_roles([]) == r
    assert slug("ООО «Ёлка-Палка»") == "ooo-elka-palka"


def test_login_and_edit(client):
    assert client.post("/api/auth/login", json={"login": "nope"}).status_code == 404
    me = client.post("/api/auth/login", json={"login": "STROYALYANS-GRUPP "}).json()
    assert me["id"] == "U_5658" and [r["key"] for r in me["roles"]][:3] == ["owner", "ceo", "cfo"]
    r = client.put("/api/companies/U_5658", json={"name": "СтройАльянс", "description": "Строим дома", "roles": [{"preset": "owner"}]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["name"] == "СтройАльянс" and "## Со слов компании\nСтроим дома" in body["narrative"]
    assert [u["role"] for u in body["users"]][:2] == ["owner", "ceo"]               # свои роли добавить нельзя: набор фиксирован
    assert client.put("/api/companies/U_5658", json={"answers": {"Q19": "huge"}}).status_code == 422
    assert client.put("/api/companies/U_5658", json={"login": "Плохой логин"}).status_code == 422
    assert client.post("/api/companies/seed", json={"overwrite": True}).json()["seeded"]
    assert client.get("/api/companies/U_5658").json()["name"] == "СтройАльянс Групп"


def test_register_flow(client):
    rows = client.get("/api/dataset/companies", params={"min_revenue_bln": 0}).json()
    assert {r["id"] for r in rows} == {"U_1", "U_2", "U_3"}
    p = client.get("/api/register/preview/U_1").json()
    assert p["summary"]["sector"] == "торговля" and p["summary"]["trade_countries"] == ["Китай", "Турция"]
    assert p["answers"]["Q19"] == "gt15" and "Q01" in p["locked"] and p["answers"]["Q01"][0]["tag"].startswith("INDUSTRY.46")
    assert "ФТС" in p["notes"]["Q07"]
    answers = {**p["answers"], "Q02": {"b2b": 100}, "Q05": "none", "Q07": "10_30", "Q10": {"raw": 60, "staff": 40}, "Q11": [],
               "Q12": "floating", "Q15": ["none"], "Q18": ["none"], "Q19": "lt1"}
    bad = client.post("/api/register", json={"synthetic_id": "U_1", "login": "opt-torg", "name": "ОптТорг", "answers": {}, "roles": [{"preset": "ceo"}]})
    assert bad.status_code == 422 and "обязательный" in bad.text
    body = {"synthetic_id": "U_1", "login": "opt-torg", "name": "ОптТорг", "description": "Оптом возим товары из Китая",
            "answers": answers, "roles": [{"preset": "ceo"}, {"title": "Закупщик", "preset": "procurement"}]}
    r = client.post("/api/register", json=body)
    if r.status_code == 422 and "Q11" in r.text:                 # Q11 обязателен — сырьё/товар
        body["answers"]["Q11"] = [{"tag": "COMMODITY.OIL", "role": "INPUT"}]
        r = client.post("/api/register", json=body)
    assert r.status_code == 201, r.text
    assert [x["key"] for x in r.json()["roles"]] == ["owner", "ceo", "cfo", "accountant", "treasurer", "clevel", "other"]
    c = client.get("/api/companies/U_1").json()
    assert c["answers"]["Q19"] == "gt15"                          # заблокированный ответ — из данных, не из формы
    assert c["answers"]["Q24"] == "Оптом возим товары из Китая" and "Со слов компании" in c["narrative"]
    assert client.post("/api/register", json=body).status_code == 409
    assert client.post("/api/auth/login", json={"login": "opt-torg"}).json()["name"] == "ОптТорг"
    assert client.get("/api/register/preview/U_1").json()["registered"]["login"] == "opt-torg"
